"""API routes. Each one validates the request, calls db/crud.py (and the agent where needed)
and returns a Pydantic model.

The routes are plain `def` on purpose: the database session and the agent calls are
synchronous, so FastAPI runs them in a thread pool instead of blocking the server.

Every route except register and login needs a login token, and only ever touches the
data of the account that token belongs to.
"""

import logging
from typing import Annotated

from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, Request, Response, UploadFile, status

from db import crud
from graph import llm_graph
from models.models import (
    AccountCreate,
    AccountOut,
    AccountUpdate,
    AnalysisCreate,
    AnalysisOut,
    AnalysisStatus,
    Currency,
    LoginModel,
    PasswordResetConfirm,
    PasswordResetRequest,
    PlanCreate,
    PlanOut,
    PlanStatusUpdate,
    StatementOut,
    TokenOut,
)
from routes import limits
from routes.auth import CurrentAccount, SessionDep, create_access_token
from services.email import send_email
from settings.settings import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")

AGENT_FAILED = "The assistant could not answer right now. Please try again later."


def not_found(what: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{what} not found")


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------

@router.post("/register", response_model=AccountOut, status_code=status.HTTP_201_CREATED, tags=["Accounts"])
def register(account: AccountCreate, request: Request, session: SessionDep):
    ip = limits.client_ip(request)
    if limits.registrations.is_blocked(ip):
        raise limits.too_many("Too many accounts created from this network. Please try again later.")
    limits.registrations.hit(ip)
    try:
        return crud.create_account(session, account)
    except crud.EmailAlreadyRegisteredError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered") from None


@router.post("/login", response_model=TokenOut, tags=["Accounts"])
def login(credentials: LoginModel, request: Request, session: SessionDep):
    email = credentials.email.strip().lower()
    ip = limits.client_ip(request)
    # Checked before the password, so a blocked attacker learns nothing even with the right one.
    if limits.login_is_blocked(email, ip):
        raise limits.too_many("Too many failed attempts. Please wait a few minutes and try again.")
    account = crud.authenticate_account(session, email, credentials.password.get_secret_value())
    if account is None:
        limits.record_login_failure(email, ip)
        # Same answer for an unknown email and a wrong password, so neither can be guessed.
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")
    limits.record_login_success(email)
    version = crud.get_token_version(session, account.id) or 0
    return TokenOut(access_token=create_access_token(account.id, version))


RESET_EMAIL_SUBJECT = "Tu código para cambiar la contraseña de Yara"
RESET_EMAIL_BODY = """Hola, {name}:

Tu código para crear una contraseña nueva en Yara es:

    {code}

Vence en {minutes} minutos. Si no lo pediste, ignora este correo: tu contraseña sigue igual.

Yara, tu asistente de finanzas
"""


@router.post("/password-reset/request", status_code=status.HTTP_202_ACCEPTED, tags=["Accounts"])
def request_password_reset(
    data: PasswordResetRequest, request: Request, session: SessionDep, background: BackgroundTasks
):
    """Email a 6-digit code to reset the password.

    The answer is the same whether or not the email has an account, and the email is sent
    after the response, so neither the content nor the timing reveals who is registered.
    """
    email = data.email.strip().lower()
    ip = limits.client_ip(request)
    if limits.reset_requests.is_blocked(email) or limits.reset_requests_by_ip.is_blocked(ip):
        raise limits.too_many("Too many codes requested. Please wait before asking for another one.")
    limits.reset_requests.hit(email)
    limits.reset_requests_by_ip.hit(ip)
    minutes = settings.PASSWORD_RESET_CODE_MINUTES
    issued = crud.create_password_reset_code(session, email, timedelta(minutes=minutes))
    if issued is not None:
        account, code = issued
        body = RESET_EMAIL_BODY.format(name=account.full_name, code=code, minutes=minutes)
        background.add_task(send_email, account.email, RESET_EMAIL_SUBJECT, body)
    return {"detail": "If the email has an account, a code is on its way."}


@router.post("/password-reset/confirm", response_model=TokenOut, tags=["Accounts"])
def confirm_password_reset(data: PasswordResetConfirm, request: Request, session: SessionDep):
    """Set a new password with the emailed code. Signs out every other session and returns a
    fresh login token, so the app goes straight in."""
    ip = limits.client_ip(request)
    if limits.reset_failures_by_ip.is_blocked(ip):
        raise limits.too_many("Too many wrong codes. Please wait a few minutes and try again.")
    try:
        account = crud.reset_password_with_code(
            session, data.email, data.code, data.password.get_secret_value(), settings.PASSWORD_RESET_MAX_ATTEMPTS
        )
    except crud.InvalidResetCodeError:
        limits.reset_failures_by_ip.hit(ip)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired code") from None
    # The owner proved access to the email: clear the failed logins that may have locked it.
    limits.record_login_success(account.email)
    version = crud.get_token_version(session, account.id) or 0
    return TokenOut(access_token=create_access_token(account.id, version))


@router.get("/account", response_model=AccountOut, tags=["Accounts"])
def get_account(account: CurrentAccount):
    return account


@router.patch("/account", response_model=AccountOut, tags=["Accounts"])
def update_account(changes: AccountUpdate, account: CurrentAccount, session: SessionDep):
    """Change the profile. A new password needs `current_password` and signs out every session,
    this one included: log in again with the new password."""
    try:
        return crud.update_account(session, account.id, changes)
    except crud.InvalidPasswordError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Current password is incorrect") from None


@router.delete("/account", status_code=status.HTTP_204_NO_CONTENT, tags=["Accounts"])
def delete_account(account: CurrentAccount, session: SessionDep):
    """Delete the account together with its analyses and plans."""
    crud.delete_account(session, account.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Analyses
# ---------------------------------------------------------------------------

@router.post("/analyses", response_model=AnalysisOut, status_code=status.HTTP_201_CREATED, tags=["Analyses"])
def create_analysis(data: AnalysisCreate, account: CurrentAccount, session: SessionDep):
    """Store the financial snapshot, ask the agent for its diagnosis and return both.

    The request waits for the agent, which can take several seconds. If the agent fails,
    the analysis stays stored with status `failed` and the response is a 502; retry it with
    `POST /analyses/{id}/retry`.
    """
    with limits.agent_slot(account.id):
        limits.check_agent_quota(session, account.id)
        analysis = crud.create_analysis(session, account.id, data)
        return _run_analysis(session, account.id, analysis.id, data)


def _run_analysis(session: SessionDep, user_id: int, analysis_id: int, data: AnalysisCreate) -> AnalysisOut:
    """Run the agent on a stored analysis. Call it holding limits.agent_slot, after the quota check."""
    crud.record_agent_usage(session, user_id, "analysis")
    crud.set_analysis_status(session, analysis_id, AnalysisStatus.processing)
    try:
        feedback = llm_graph.run_analysis(data)
    except Exception:
        logger.exception("Analysis %s: the agent failed", analysis_id)
        crud.set_analysis_status(session, analysis_id, AnalysisStatus.failed)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=AGENT_FAILED) from None
    return crud.save_analysis_feedback(session, analysis_id, feedback)


@router.post("/analyses/{analysis_id}/retry", response_model=AnalysisOut, tags=["Analyses"])
def retry_analysis(analysis_id: int, account: CurrentAccount, session: SessionDep):
    """Ask the agent again for an analysis that failed. Only failed analyses can be retried."""
    analysis = crud.get_analysis(session, analysis_id, user_id=account.id)
    if analysis is None:
        raise not_found("Analysis")
    if analysis.status is not AnalysisStatus.failed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"The analysis is {analysis.status.value}; only a failed analysis can be retried",
        )
    data = AnalysisCreate.model_validate(analysis.model_dump(include=set(AnalysisCreate.model_fields)))
    with limits.agent_slot(account.id):
        limits.check_agent_quota(session, account.id)
        return _run_analysis(session, account.id, analysis.id, data)


@router.get("/analyses", response_model=list[AnalysisOut], tags=["Analyses"])
def list_analyses(account: CurrentAccount, session: SessionDep):
    """The account's analyses, newest first."""
    return crud.list_analyses(session, account.id)


@router.get("/analyses/{analysis_id}", response_model=AnalysisOut, tags=["Analyses"])
def get_analysis(analysis_id: int, account: CurrentAccount, session: SessionDep):
    analysis = crud.get_analysis(session, analysis_id, user_id=account.id)
    if analysis is None:
        raise not_found("Analysis")
    return analysis


@router.delete("/analyses/{analysis_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Analyses"])
def delete_analysis(analysis_id: int, account: CurrentAccount, session: SessionDep):
    """Delete the analysis together with its plans."""
    if not crud.delete_analysis(session, analysis_id, user_id=account.id):
        raise not_found("Analysis")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/analyses/{analysis_id}/plans", response_model=list[PlanOut], tags=["Plans"])
def list_analysis_plans(analysis_id: int, account: CurrentAccount, session: SessionDep):
    """The plans built from one analysis, newest first."""
    if crud.get_analysis(session, analysis_id, user_id=account.id) is None:
        raise not_found("Analysis")
    return crud.list_plans(session, analysis_id, user_id=account.id)


# ---------------------------------------------------------------------------
# Plans
# ---------------------------------------------------------------------------

@router.post("/plans", response_model=PlanOut, status_code=status.HTTP_201_CREATED, tags=["Plans"])
def create_plan(data: PlanCreate, account: CurrentAccount, session: SessionDep):
    """Ask the agent for a plan that reaches the chosen goal, based on one of the account's analyses.

    The request waits for the agent. Nothing is stored if the agent fails (502).
    """
    analysis = crud.get_analysis(session, data.analysis_id, user_id=account.id)
    if analysis is None:
        raise not_found("Analysis")
    if analysis.status is not AnalysisStatus.completed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"The analysis is {analysis.status.value}; a plan needs a completed analysis",
        )
    # Checked before calling the agent, so a bad request does not cost a model call.
    if data.target_debt_id is not None and all(debt.id != data.target_debt_id for debt in analysis.debts):
        raise not_found("Debt")
    with limits.agent_slot(account.id):
        limits.check_agent_quota(session, account.id)
        crud.record_agent_usage(session, account.id, "plan")
        try:
            feedback = llm_graph.run_plan(analysis, data)
        except Exception:
            logger.exception("Plan for analysis %s: the agent failed", analysis.id)
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=AGENT_FAILED) from None
    return crud.create_plan(session, data, feedback, user_id=account.id)


@router.get("/plans", response_model=list[PlanOut], tags=["Plans"])
def list_plans(account: CurrentAccount, session: SessionDep):
    """Every plan of the account, newest first."""
    return crud.list_plans_for_user(session, account.id)


@router.get("/plans/{plan_id}", response_model=PlanOut, tags=["Plans"])
def get_plan(plan_id: int, account: CurrentAccount, session: SessionDep):
    plan = crud.get_plan(session, plan_id, user_id=account.id)
    if plan is None:
        raise not_found("Plan")
    return plan


@router.patch("/plans/{plan_id}/status", response_model=PlanOut, tags=["Plans"])
def update_plan_status(plan_id: int, change: PlanStatusUpdate, account: CurrentAccount, session: SessionDep):
    """Mark the plan as pending, in progress or completed."""
    try:
        return crud.update_plan_status(session, plan_id, change.status, user_id=account.id)
    except crud.NotFoundError:
        raise not_found("Plan") from None


@router.delete("/plans/{plan_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Plans"])
def delete_plan(plan_id: int, account: CurrentAccount, session: SessionDep):
    if not crud.delete_plan(session, plan_id, user_id=account.id):
        raise not_found("Plan")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Bank statements
# ---------------------------------------------------------------------------

# A CSV is sent to the model as text: keep it to a size that fits comfortably in one prompt.
MAX_CSV_BYTES = 300 * 1024


@router.post("/statements", response_model=StatementOut, tags=["Statements"])
def read_statement(
    account: CurrentAccount,
    session: SessionDep,
    file: Annotated[UploadFile, File(description="The bank statement: a PDF, or a CSV export.")],
    currency: Annotated[Currency | None, Form(description="Currency the user expects, as a hint.")] = None,
):
    """Read a bank statement with the agent and return monthly figures to prefill a new analysis.

    The file is only held in memory for the request: it is never stored, and neither is the answer.
    """
    max_bytes = settings.MAX_STATEMENT_MB * 1024 * 1024
    content = file.file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"The file is larger than {settings.MAX_STATEMENT_MB} MB",
        )
    if not content:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="The file is empty")
    # Decided by the content, not by the name or type the client claims.
    if content.startswith(b"%PDF-"):
        kind = "pdf"
    else:
        try:
            content.decode("utf-8")
        except UnicodeDecodeError:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Upload a PDF or a CSV file"
            ) from None
        if len(content) > MAX_CSV_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"A CSV statement can be at most {MAX_CSV_BYTES // 1024} KB",
            )
        kind = "csv"

    with limits.agent_slot(account.id):
        limits.check_agent_quota(session, account.id)
        crud.record_agent_usage(session, account.id, "statement")
        try:
            extraction = llm_graph.run_statement(content, kind, currency.value if currency else None)
        except Exception:
            logger.exception("Statement for account %s: the agent failed", account.id)
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=AGENT_FAILED) from None
    return StatementOut.from_extraction(extraction)
