"""API routes. Each one validates the request, calls db/crud.py (and the agent where needed)
and returns a Pydantic model.

The routes are plain `def` on purpose: the database session and the agent calls are
synchronous, so FastAPI runs them in a thread pool instead of blocking the server.

Every route except register and login needs a login token, and only ever touches the
data of the account that token belongs to.
"""

import logging

from fastapi import APIRouter, HTTPException, Response, status

from db import crud
from graph import llm_graph
from models.models import (
    AccountCreate,
    AccountOut,
    AccountUpdate,
    AnalysisCreate,
    AnalysisOut,
    AnalysisStatus,
    LoginModel,
    PlanCreate,
    PlanOut,
    PlanStatusUpdate,
    TokenOut,
)
from routes.auth import CurrentAccount, SessionDep, create_access_token

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")

AGENT_FAILED = "The assistant could not answer right now. Please try again later."


def not_found(what: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{what} not found")


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------

@router.post("/register", response_model=AccountOut, status_code=status.HTTP_201_CREATED, tags=["Accounts"])
def register(account: AccountCreate, session: SessionDep):
    try:
        return crud.create_account(session, account)
    except crud.EmailAlreadyRegisteredError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered") from None


@router.post("/login", response_model=TokenOut, tags=["Accounts"])
def login(credentials: LoginModel, session: SessionDep):
    account = crud.authenticate_account(session, credentials.email, credentials.password.get_secret_value())
    if account is None:
        # Same answer for an unknown email and a wrong password, so neither can be guessed.
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")
    return TokenOut(access_token=create_access_token(account.id))


@router.get("/account", response_model=AccountOut, tags=["Accounts"])
def get_account(account: CurrentAccount):
    return account


@router.patch("/account", response_model=AccountOut, tags=["Accounts"])
def update_account(changes: AccountUpdate, account: CurrentAccount, session: SessionDep):
    return crud.update_account(session, account.id, changes)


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
    the analysis stays stored with status `failed` and the response is a 502.
    """
    analysis = crud.create_analysis(session, account.id, data)
    crud.set_analysis_status(session, analysis.id, AnalysisStatus.processing)
    try:
        feedback = llm_graph.run_analysis(data)
    except Exception:
        logger.exception("Analysis %s: the agent failed", analysis.id)
        crud.set_analysis_status(session, analysis.id, AnalysisStatus.failed)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=AGENT_FAILED) from None
    return crud.save_analysis_feedback(session, analysis.id, feedback)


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
