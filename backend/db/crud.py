"""CRUD operations. Every function takes a session and returns the Pydantic `*Out` models.

Conventions:
- `get_*` returns None when the row does not exist.
- `list_*` returns a list, newest first.
- Functions that change a row raise NotFoundError when it does not exist.
- `delete_*` returns True when a row was deleted and False when there was nothing to delete.
- Each function commits its own changes.
- `user_id`, where accepted, restricts the operation to rows that belong to that account;
  pass the authenticated user's id so nobody can read or change someone else's data.
"""

import hashlib
import hmac
import secrets
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from db.security import DUMMY_HASH, hash_password, verify_password
from db.tables import Account, AgentUsage, Analysis, Debt, PasswordResetCode, Plan, Saving
from models.models import (
    AccountCreate,
    AccountOut,
    AccountUpdate,
    AnalysisCreate,
    AnalysisFeedback,
    AnalysisOut,
    AnalysisStatus,
    PlanCreate,
    PlanFeedback,
    PlanOut,
    PlanStatus,
)


class NotFoundError(Exception):
    """The row the operation needs does not exist (or does not belong to the user)."""


class EmailAlreadyRegisteredError(Exception):
    """An account with that email already exists."""


class InvalidPasswordError(Exception):
    """The current password sent to authorize a change does not match."""


class InvalidResetCodeError(Exception):
    """The password reset code is wrong, expired, used up, or the email has no account."""


def _normalize_email(email: str) -> str:
    return email.strip().lower()


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------

def _account_out(account: Account) -> AccountOut:
    return AccountOut.model_validate(account, from_attributes=True)


def create_account(session: Session, data: AccountCreate) -> AccountOut:
    email = _normalize_email(data.email)
    account = Account(
        full_name=data.full_name,
        email=email,
        password_hash=hash_password(data.password.get_secret_value()),
        location=data.location,
    )
    session.add(account)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise EmailAlreadyRegisteredError(email) from error
    return _account_out(account)


def get_account(session: Session, account_id: int) -> AccountOut | None:
    account = session.get(Account, account_id)
    return _account_out(account) if account else None


def get_account_by_email(session: Session, email: str) -> AccountOut | None:
    account = session.scalar(select(Account).where(Account.email == _normalize_email(email)))
    return _account_out(account) if account else None


def authenticate_account(session: Session, email: str, password: str) -> AccountOut | None:
    """Return the account when the email and password match; None otherwise. Use it for login."""
    account = session.scalar(select(Account).where(Account.email == _normalize_email(email)))
    if account is None:
        # Hash anyway, so an unknown email takes as long as a wrong password and cannot be told apart.
        verify_password(password, DUMMY_HASH)
        return None
    if not verify_password(password, account.password_hash):
        return None
    return _account_out(account)


def get_token_version(session: Session, account_id: int) -> int | None:
    """The version login tokens of this account must carry; None when the account does not exist."""
    return session.scalar(select(Account.token_version).where(Account.id == account_id))


def update_account(session: Session, account_id: int, data: AccountUpdate) -> AccountOut:
    """Change only the fields that were sent.

    A new password needs the current one (InvalidPasswordError otherwise) and invalidates
    every login token issued before it.
    """
    account = session.get(Account, account_id)
    if account is None:
        raise NotFoundError(f"account {account_id}")
    changes = data.model_dump(exclude_unset=True)
    password = changes.pop("password", None)
    current_password = changes.pop("current_password", None)
    if password is not None:
        if current_password is None or not verify_password(
            current_password.get_secret_value(), account.password_hash
        ):
            raise InvalidPasswordError()
        account.password_hash = hash_password(password.get_secret_value())
        account.token_version += 1
    for field, value in changes.items():
        if value is not None:
            setattr(account, field, value)
    session.commit()
    return _account_out(account)


def delete_account(session: Session, account_id: int) -> bool:
    """Delete the account together with its analyses and plans."""
    account = session.get(Account, account_id)
    if account is None:
        return False
    session.delete(account)
    session.commit()
    return True


# ---------------------------------------------------------------------------
# Password reset
# ---------------------------------------------------------------------------

def _reset_code_hash(code: str) -> str:
    """HMAC of the code with the token secret: a leaked table does not reveal live codes."""
    from settings.settings import settings

    key = settings.API_AUTH_KEY.get_secret_value().encode()
    return hmac.new(key, code.encode(), hashlib.sha256).hexdigest()


def _as_utc(moment: datetime) -> datetime:
    # SQLite gives back naive datetimes; PostgreSQL gives aware ones.
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def create_password_reset_code(
    session: Session, email: str, valid_for: timedelta
) -> tuple[AccountOut, str] | None:
    """Issue a 6-digit code for the account with this email, cancelling any earlier one.

    Returns the account and the code (to email; only its HMAC is stored), or None when no
    account has the email. Callers must answer the same either way.
    """
    account = session.scalar(select(Account).where(Account.email == _normalize_email(email)))
    if account is None:
        return None
    now = datetime.now(timezone.utc)
    session.execute(
        update(PasswordResetCode)
        .where(PasswordResetCode.account_id == account.id, PasswordResetCode.used_at.is_(None))
        .values(used_at=now)
    )
    code = f"{secrets.randbelow(1_000_000):06d}"
    session.add(PasswordResetCode(account_id=account.id, code_hash=_reset_code_hash(code), expires_at=now + valid_for))
    session.commit()
    return _account_out(account), code


def reset_password_with_code(
    session: Session, email: str, code: str, new_password: str, max_attempts: int
) -> AccountOut:
    """Set a new password if `code` is the account's live reset code.

    The code works once, until it expires, and for at most `max_attempts` wrong guesses.
    Success also invalidates every login token issued before. Raises InvalidResetCodeError.
    """
    account = session.scalar(select(Account).where(Account.email == _normalize_email(email)))
    if account is None:
        raise InvalidResetCodeError()
    reset = session.scalar(
        select(PasswordResetCode)
        .where(PasswordResetCode.account_id == account.id, PasswordResetCode.used_at.is_(None))
        .order_by(PasswordResetCode.id.desc())
    )
    now = datetime.now(timezone.utc)
    if reset is None or _as_utc(reset.expires_at) <= now or reset.attempts >= max_attempts:
        raise InvalidResetCodeError()
    if not hmac.compare_digest(reset.code_hash, _reset_code_hash(code)):
        reset.attempts += 1
        session.commit()
        raise InvalidResetCodeError()
    reset.used_at = now
    account.password_hash = hash_password(new_password)
    account.token_version += 1
    session.commit()
    return _account_out(account)


# ---------------------------------------------------------------------------
# Analyses
# ---------------------------------------------------------------------------

def _analysis_out(analysis: Analysis) -> AnalysisOut:
    return AnalysisOut.model_validate(analysis, from_attributes=True)


def _find_analysis(session: Session, analysis_id: int, user_id: int | None) -> Analysis | None:
    query = select(Analysis).where(Analysis.id == analysis_id)
    if user_id is not None:
        query = query.where(Analysis.user_id == user_id)
    return session.scalar(query)


def _require_analysis(session: Session, analysis_id: int, user_id: int | None) -> Analysis:
    analysis = _find_analysis(session, analysis_id, user_id)
    if analysis is None:
        raise NotFoundError(f"analysis {analysis_id}")
    return analysis


def create_analysis(session: Session, user_id: int, data: AnalysisCreate) -> AnalysisOut:
    """Store the user's financial snapshot as a pending analysis, with its debts and savings."""
    if session.get(Account, user_id) is None:
        raise NotFoundError(f"account {user_id}")
    analysis = Analysis(
        user_id=user_id,
        currency=data.currency,
        monthly_income=data.monthly_income,
        monthly_expenses=data.monthly_expenses,
        monthly_debt_payments=data.monthly_debt_payments,
        description=data.description,
        status=AnalysisStatus.pending,
        recommendations=[],
        debts=[Debt(**debt.model_dump()) for debt in data.debts],
        savings=[Saving(**saving.model_dump()) for saving in data.savings],
    )
    session.add(analysis)
    session.commit()
    return _analysis_out(analysis)


def get_analysis(session: Session, analysis_id: int, user_id: int | None = None) -> AnalysisOut | None:
    analysis = _find_analysis(session, analysis_id, user_id)
    return _analysis_out(analysis) if analysis else None


def list_analyses(session: Session, user_id: int) -> list[AnalysisOut]:
    query = select(Analysis).where(Analysis.user_id == user_id).order_by(Analysis.created_at.desc(), Analysis.id.desc())
    return [_analysis_out(analysis) for analysis in session.scalars(query)]


def save_analysis_feedback(
    session: Session, analysis_id: int, feedback: AnalysisFeedback, user_id: int | None = None
) -> AnalysisOut:
    """Store what the agent wrote (the output of analysis_graph) and mark the analysis completed."""
    analysis = _require_analysis(session, analysis_id, user_id)
    analysis.score = feedback.score
    analysis.summary = feedback.summary
    analysis.recommendations = list(feedback.recommendations)
    analysis.status = AnalysisStatus.completed
    session.commit()
    return _analysis_out(analysis)


def set_analysis_status(
    session: Session, analysis_id: int, status: AnalysisStatus, user_id: int | None = None
) -> AnalysisOut:
    """Move the analysis to another status, e.g. processing while the agent runs or failed on error."""
    analysis = _require_analysis(session, analysis_id, user_id)
    analysis.status = status
    session.commit()
    return _analysis_out(analysis)


def fail_stale_analyses(session: Session, older_than: timedelta) -> int:
    """Mark as failed the analyses left pending or processing for longer than `older_than`.

    The agent runs inside the request, so an analysis only stays processing when the server
    stopped mid-call (a deploy or a crash). Returns how many were marked.
    """
    cutoff = datetime.now(timezone.utc) - older_than
    result = session.execute(
        update(Analysis)
        .where(Analysis.status.in_([AnalysisStatus.pending, AnalysisStatus.processing]))
        .where(Analysis.created_at < cutoff)
        .values(status=AnalysisStatus.failed)
    )
    session.commit()
    return result.rowcount or 0


def delete_analysis(session: Session, analysis_id: int, user_id: int | None = None) -> bool:
    """Delete the analysis together with its debts, savings and plans."""
    analysis = _find_analysis(session, analysis_id, user_id)
    if analysis is None:
        return False
    session.delete(analysis)
    session.commit()
    return True


# ---------------------------------------------------------------------------
# Plans
# ---------------------------------------------------------------------------

def _plan_out(plan: Plan) -> PlanOut:
    return PlanOut.model_validate(plan, from_attributes=True)


def _find_plan(session: Session, plan_id: int, user_id: int | None) -> Plan | None:
    query = select(Plan).where(Plan.id == plan_id)
    if user_id is not None:
        query = query.join(Analysis).where(Analysis.user_id == user_id)
    return session.scalar(query)


def create_plan(
    session: Session, data: PlanCreate, feedback: PlanFeedback, user_id: int | None = None
) -> PlanOut:
    """Store a plan: the user's goal (`data`) plus what the agent wrote (`feedback`, from plan_graph)."""
    analysis = _require_analysis(session, data.analysis_id, user_id)
    if data.target_debt_id is not None and all(debt.id != data.target_debt_id for debt in analysis.debts):
        raise NotFoundError(f"debt {data.target_debt_id} in analysis {analysis.id}")
    plan = Plan(
        analysis_id=analysis.id,
        goal=data.goal,
        target_debt_id=data.target_debt_id,
        purchase=data.purchase.model_dump(mode="json") if data.purchase else None,
        saving_goal=data.saving_goal.model_dump(mode="json") if data.saving_goal else None,
        status=PlanStatus.pending,
        name=feedback.name,
        description=feedback.description,
        recommendations=list(feedback.recommendations),
        steps=list(feedback.steps),
    )
    session.add(plan)
    session.commit()
    return _plan_out(plan)


def get_plan(session: Session, plan_id: int, user_id: int | None = None) -> PlanOut | None:
    plan = _find_plan(session, plan_id, user_id)
    return _plan_out(plan) if plan else None


def list_plans(session: Session, analysis_id: int, user_id: int | None = None) -> list[PlanOut]:
    """Plans built from one analysis."""
    query = select(Plan).where(Plan.analysis_id == analysis_id)
    if user_id is not None:
        query = query.join(Analysis).where(Analysis.user_id == user_id)
    query = query.order_by(Plan.created_at.desc(), Plan.id.desc())
    return [_plan_out(plan) for plan in session.scalars(query)]


def list_plans_for_user(session: Session, user_id: int) -> list[PlanOut]:
    """Every plan of an account, across all its analyses."""
    query = (
        select(Plan)
        .join(Analysis)
        .where(Analysis.user_id == user_id)
        .order_by(Plan.created_at.desc(), Plan.id.desc())
    )
    return [_plan_out(plan) for plan in session.scalars(query)]


def update_plan_status(
    session: Session, plan_id: int, status: PlanStatus, user_id: int | None = None
) -> PlanOut:
    """Move the plan to another status, stamping when it was started and completed."""
    plan = _find_plan(session, plan_id, user_id)
    if plan is None:
        raise NotFoundError(f"plan {plan_id}")
    today = date.today()
    plan.status = status
    if status is PlanStatus.pending:
        plan.started_at = None
        plan.completed_at = None
    elif status is PlanStatus.in_progress:
        plan.started_at = plan.started_at or today
        plan.completed_at = None
    else:
        plan.started_at = plan.started_at or today
        plan.completed_at = today
    session.commit()
    return _plan_out(plan)


def delete_plan(session: Session, plan_id: int, user_id: int | None = None) -> bool:
    plan = _find_plan(session, plan_id, user_id)
    if plan is None:
        return False
    session.delete(plan)
    session.commit()
    return True


# ---------------------------------------------------------------------------
# Agent usage (daily limit)
# ---------------------------------------------------------------------------

def record_agent_usage(session: Session, user_id: int, kind: str) -> None:
    """Count one call to the agent for the account. Failed calls count too: they are billed."""
    session.add(AgentUsage(user_id=user_id, kind=kind))
    session.commit()


def count_agent_usage(session: Session, user_id: int | None, window: timedelta = timedelta(days=1)) -> int:
    """How many agent calls the account made within the last `window`; every account's when user_id is None."""
    since = datetime.now(timezone.utc) - window
    query = select(func.count()).select_from(AgentUsage).where(AgentUsage.created_at >= since)
    if user_id is not None:
        query = query.where(AgentUsage.user_id == user_id)
    return session.scalar(query) or 0
