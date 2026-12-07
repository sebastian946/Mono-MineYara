from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Self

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


class PlanStatus(str, Enum):
    pending = "pending"
    in_progress = "in_progress"
    completed = "completed"


# API models.

class AccountCreate(BaseModel):
    full_name: str = Field(min_length=1)
    email: EmailStr
    password: SecretStr = Field(min_length=8)
    location: str


class AccountOut(BaseModel):
    id: int
    full_name: str
    email: EmailStr
    location: str


class AccountUpdate(BaseModel):
    """Fields of an account that can be changed; send only the ones to change."""

    full_name: str | None = Field(default=None, min_length=1)
    password: SecretStr | None = Field(default=None, min_length=8)
    location: str | None = None


class LoginModel(BaseModel):
    email: EmailStr
    password: SecretStr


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
    name: str
    amount: Decimal = Field(ge=0)
    interest_rate: Decimal = Field(ge=0)
    due_date: date


class DebtOut(DebtInfo):
    id: int


class SavingInfo(BaseModel):
    """Money the user already has saved."""

    name: str
    amount: Decimal = Field(ge=0)


class AnalysisCreate(BaseModel):
    """Snapshot of the user's finances. A user can create as many as they want.

    Sent by the client; the user comes from the authenticated session, not the body.
    """

    # Every amount of the analysis, and of the plans built from it, is in this currency.
    currency: Currency = Currency.COP
    monthly_income: Decimal = Field(ge=0)
    # Living expenses, excluding debt payments.
    monthly_expenses: Decimal = Field(ge=0)
    monthly_debt_payments: Decimal = Field(default=Decimal("0"), ge=0)
    description: str
    debts: list[DebtInfo] = Field(default_factory=list)
    savings: list[SavingInfo] = Field(default_factory=list)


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
    debts: list[DebtOut] = Field(default_factory=list)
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

    name: str
    price: Decimal = Field(ge=0)
    timeframe_months: int = Field(gt=0, description="How many months the user wants to save for this purchase.")


class SavingGoal(BaseModel):
    """What the user wants to save (goal = saving)."""

    name: str
    target_amount: Decimal = Field(gt=0)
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
