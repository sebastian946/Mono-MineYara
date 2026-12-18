from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Annotated, Self

from pydantic import BaseModel, EmailStr, Field, SecretStr, computed_field, model_validator


class GoalType(str, Enum):
    debt = "debt"
    purchase = "purchase"
    income = "income"
    saving = "saving"


class AnalysisStatus(str, Enum):
    pending = "pending"
    processing = "processing"
    completed = "completed"
    failed = "failed"


class DebtLevel(str, Enum):
    low = "low"
    moderate = "moderate"
    high = "high"
    critical = "critical"


# Debt level by share of monthly income spent on debt payments: below each limit -> that level,
# at or above the last limit -> critical.
DEBT_LEVEL_LIMITS: list[tuple[Decimal, DebtLevel]] = [
    (Decimal("0.20"), DebtLevel.low),
    (Decimal("0.35"), DebtLevel.moderate),
    (Decimal("0.50"), DebtLevel.high),
]


class Currency(str, Enum):
    """Currencies an analysis can be expressed in (ISO 4217 codes).

    The mobile app lists the same codes in src/lib/format.ts; add a currency in both places.
    """

    COP = "COP"
    USD = "USD"
    EUR = "EUR"
    MXN = "MXN"
    ARS = "ARS"
    CLP = "CLP"
    PEN = "PEN"
    BRL = "BRL"


# Field limits. They keep prompts (billed per token) and rows bounded, and match the column sizes
# in db/tables.py, so an oversized value is a 422 instead of a database error.
Name = Annotated[str, Field(min_length=1, max_length=200)]
LongText = Annotated[str, Field(max_length=2000)]
# Money columns are Numeric(14, 2): up to 999,999,999,999.99.
Money = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
# Yearly interest rate in percent; the column is Numeric(8, 4).
Rate = Annotated[Decimal, Field(ge=0, le=1000, decimal_places=4)]
# Argon2 hashing time grows with the password; cap it so a huge one cannot tie up the server.
Password = Annotated[SecretStr, Field(min_length=8, max_length=128)]
MAX_ITEMS = 30


class PlanStatus(str, Enum):
    pending = "pending"
    in_progress = "in_progress"
    completed = "completed"


# API models.

class AccountCreate(BaseModel):
    full_name: Name
    email: EmailStr
    password: Password
    location: Annotated[str, Field(max_length=200)]


class AccountOut(BaseModel):
    id: int
    full_name: str
    email: EmailStr
    location: str


class AccountUpdate(BaseModel):
    """Fields of an account that can be changed; send only the ones to change.

    Changing the password needs the current one too, so a stolen token alone cannot take over
    the account. A password change signs out every other session (their tokens stop working).
    """

    full_name: Name | None = None
    password: Password | None = None
    current_password: Annotated[SecretStr, Field(max_length=128)] | None = None
    location: Annotated[str, Field(max_length=200)] | None = None

    @model_validator(mode="after")
    def check_current_password(self) -> Self:
        if self.password is not None and self.current_password is None:
            raise ValueError("current_password is required to change the password")
        return self


class LoginModel(BaseModel):
    email: EmailStr
    password: Annotated[SecretStr, Field(max_length=128)]


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    email: EmailStr
    # The 6-digit code emailed by POST /password-reset/request.
    code: Annotated[str, Field(pattern=r"^\d{6}$")]
    password: Password


class TokenOut(BaseModel):
    """Returned by login. Send it on later requests as the header `Authorization: Bearer <access_token>`."""

    access_token: str
    token_type: str = "bearer"


class ResponseModel(BaseModel):
    # HTTP status code of the response (200, 201, ...).
    status: int
    message: str


# Analysis process with llm and agents.

class DebtInfo(BaseModel):
    name: Name
    amount: Money
    interest_rate: Rate
    due_date: date


class DebtOut(DebtInfo):
    id: int


class SavingInfo(BaseModel):
    """Money the user already has saved."""

    name: Name
    amount: Money


class AnalysisCreate(BaseModel):
    """Snapshot of the user's finances. A user can create as many as they want.

    Sent by the client; the user comes from the authenticated session, not the body.
    """

    # Every amount of the analysis, and of the plans built from it, is in this currency.
    currency: Currency = Currency.COP
    monthly_income: Money
    # Living expenses, excluding debt payments.
    monthly_expenses: Money
    monthly_debt_payments: Money = Decimal("0")
    description: LongText
    debts: list[DebtInfo] = Field(default_factory=list, max_length=MAX_ITEMS)
    savings: list[SavingInfo] = Field(default_factory=list, max_length=MAX_ITEMS)


class AnalysisFeedback(BaseModel):
    """The part of the analysis the agent writes. Everything else in AnalysisOut comes from the backend."""

    score: int = Field(ge=0, le=100, description="Overall financial health, 0 (worst) to 100 (best).")
    summary: str = Field(description="Short diagnosis of the user's financial situation.")
    recommendations: list[str] = Field(description="Concrete actions the user can take, most important first.")


class AnalysisOut(AnalysisCreate):
    id: int
    user_id: int
    status: AnalysisStatus
    created_at: datetime
    debts: list[DebtOut] = Field(default_factory=list, max_length=MAX_ITEMS)
    # Filled in once the analysis is processed; None while it is pending.
    score: int | None = Field(default=None, ge=0, le=100)
    summary: str | None = None
    recommendations: list[str] = Field(default_factory=list)

    @computed_field
    @property
    def total_debt(self) -> Decimal:
        return sum((debt.amount for debt in self.debts), Decimal("0"))

    @computed_field
    @property
    def monthly_balance(self) -> Decimal:
        """What is left each month after expenses and debt payments; negative when overspending."""
        return self.monthly_income - self.monthly_expenses - self.monthly_debt_payments

    @computed_field
    @property
    def deficit(self) -> Decimal:
        """Monthly shortfall as a positive amount; 0 when the user is not overspending."""
        return max(-self.monthly_balance, Decimal("0"))

    @computed_field
    @property
    def debt_to_income_ratio(self) -> Decimal | None:
        """Share of monthly income that goes to debt payments; None when there is no income."""
        if self.monthly_income == 0:
            return None
        return (self.monthly_debt_payments / self.monthly_income).quantize(Decimal("0.0001"))

    @computed_field
    @property
    def debt_level(self) -> DebtLevel:
        ratio = self.debt_to_income_ratio
        if ratio is None:
            # No income: any debt payment is unaffordable.
            return DebtLevel.critical if self.monthly_debt_payments > 0 else DebtLevel.low
        for limit, level in DEBT_LEVEL_LIMITS:
            if ratio < limit:
                return level
        return DebtLevel.critical


# Plans: after an analysis, the user picks a goal and the agent builds a plan for it.

class BuyingInfo(BaseModel):
    """What the user wants to buy (goal = purchase)."""

    name: Name
    price: Money
    timeframe_months: int = Field(gt=0, le=600, description="How many months the user wants to save for this purchase.")


class SavingGoal(BaseModel):
    """What the user wants to save (goal = saving)."""

    name: Name
    target_amount: Annotated[Money, Field(gt=0)]
    target_date: date | None = None


class PlanCreate(BaseModel):
    """The user's choice of goal, tied to one of their analyses."""

    analysis_id: int
    goal: GoalType
    # goal = debt: id of the debt in the analysis to pay off first; None means all of them.
    # The app shows the debt by its name, but it is referenced by id.
    target_debt_id: int | None = None
    # goal = purchase.
    purchase: BuyingInfo | None = None
    # goal = saving.
    saving_goal: SavingGoal | None = None

    @model_validator(mode="after")
    def check_goal_details(self) -> Self:
        if self.goal is GoalType.purchase and self.purchase is None:
            raise ValueError("purchase is required when goal is 'purchase'")
        if self.goal is GoalType.saving and self.saving_goal is None:
            raise ValueError("saving_goal is required when goal is 'saving'")
        return self


class PlanFeedback(BaseModel):
    """The part of the plan the agent writes. Everything else in PlanOut comes from the backend."""

    name: str = Field(description="Short title of the plan.")
    description: str = Field(description="What the plan achieves and in how long.")
    recommendations: list[str] = Field(description="Supporting advice that is not a step of the plan.")
    steps: list[str] = Field(description="Concrete actions, in the order the user should take them.")


class PlanStatusUpdate(BaseModel):
    status: PlanStatus


class PlanOut(PlanCreate):
    id: int
    # The currency of the plan's analysis: a plan never has one of its own.
    currency: Currency
    status: PlanStatus
    created_at: datetime
    # Written by the agent.
    name: str
    description: str
    recommendations: list[str]
    steps: list[str]
    started_at: date | None = None
    completed_at: date | None = None


# Bank statements: the user uploads one and the agent reads it to prefill a new analysis.
# The file itself is never stored; only the answer goes back to the app.

class StatementCategory(BaseModel):
    name: str = Field(description="Expense category, e.g. housing, food, transport, subscriptions.")
    monthly_amount: float = Field(ge=0, allow_inf_nan=False, description="Average spent per month in this category.")


class StatementDebtPayment(BaseModel):
    name: str = Field(description="Who the payment goes to (bank, card, lender), without account numbers.")
    monthly_amount: float = Field(ge=0, allow_inf_nan=False, description="Average paid per month.")


class StatementExtraction(BaseModel):
    """What the agent reads from a bank statement. Amounts are monthly averages."""

    currency: Currency | None = Field(description="ISO 4217 currency of the statement, or null if unclear.")
    period_start: date | None = Field(description="First day the statement covers, if shown.")
    period_end: date | None = Field(description="Last day the statement covers, if shown.")
    monthly_income: float = Field(ge=0, allow_inf_nan=False, description="Average money received per month (salary, transfers in).")
    monthly_expenses: float = Field(ge=0, allow_inf_nan=False, description="Average living expenses per month, excluding debt payments.")
    monthly_debt_payments: float = Field(ge=0, allow_inf_nan=False, description="Average paid per month to loans and credit cards.")
    expense_categories: list[StatementCategory] = Field(description="Biggest expense categories, largest first.")
    debt_payments: list[StatementDebtPayment] = Field(description="Recurring payments to loans and cards.")
    findings: list[str] = Field(description="What the user could improve, most important first.")
    description: str = Field(description="One or two sentences, in the user's voice, describing their situation.")


def _money(value: float) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


class StatementItemOut(BaseModel):
    name: str
    monthly_amount: Decimal


class StatementOut(BaseModel):
    """A statement read by the agent, shaped so the app can prefill an AnalysisCreate with it."""

    currency: Currency | None
    period_start: date | None
    period_end: date | None
    monthly_income: Decimal
    monthly_expenses: Decimal
    monthly_debt_payments: Decimal
    expense_categories: list[StatementItemOut]
    debt_payments: list[StatementItemOut]
    findings: list[str]
    description: str

    @classmethod
    def from_extraction(cls, extraction: StatementExtraction) -> "StatementOut":
        def items(rows: list[StatementCategory] | list[StatementDebtPayment]) -> list[StatementItemOut]:
            return [
                StatementItemOut(name=row.name[:200], monthly_amount=_money(row.monthly_amount))
                for row in rows[:MAX_ITEMS]
            ]

        return cls(
            currency=extraction.currency,
            period_start=extraction.period_start,
            period_end=extraction.period_end,
            monthly_income=_money(extraction.monthly_income),
            monthly_expenses=_money(extraction.monthly_expenses),
            monthly_debt_payments=_money(extraction.monthly_debt_payments),
            expense_categories=items(extraction.expense_categories),
            debt_payments=items(extraction.debt_payments),
            findings=extraction.findings,
            description=extraction.description[:2000],
        )
