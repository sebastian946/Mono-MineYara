"""Database tables (SQLAlchemy). The Pydantic models the API exchanges live in models/models.py."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, Date, DateTime, Enum, ForeignKey, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db.db import Base
from models.models import AnalysisStatus, Currency, GoalType, PlanStatus

# JSONB on PostgreSQL; plain JSON elsewhere so tests can run on SQLite.
JsonType = JSON().with_variant(JSONB(), "postgresql")
Money = Numeric(14, 2)
# Size of the Voyage embeddings (voyage-4 default). Changing it needs a migration and a re-ingest.
EMBEDDING_DIMENSIONS = 1024


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    # Carried in every login token; raising it (on a password change) invalidates the older tokens.
    token_version: Mapped[int] = mapped_column(default=0, server_default="0")
    location: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    analyses: Mapped[list["Analysis"]] = relationship(back_populates="account", cascade="all, delete-orphan")


class Analysis(Base):
    __tablename__ = "analyses"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), index=True)
    currency: Mapped[Currency] = mapped_column(
        Enum(Currency, native_enum=False, length=3), default=Currency.COP, server_default=Currency.COP.value
    )
    monthly_income: Mapped[Decimal] = mapped_column(Money)
    monthly_expenses: Mapped[Decimal] = mapped_column(Money)
    monthly_debt_payments: Mapped[Decimal] = mapped_column(Money)
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[AnalysisStatus] = mapped_column(Enum(AnalysisStatus, native_enum=False, length=20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Written by the agent once the analysis is processed.
    score: Mapped[int | None]
    summary: Mapped[str | None] = mapped_column(Text)
    recommendations: Mapped[list[str]] = mapped_column(JsonType, default=list)

    account: Mapped[Account] = relationship(back_populates="analyses")
    debts: Mapped[list["Debt"]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan", order_by="Debt.id"
    )
    savings: Mapped[list["Saving"]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan", order_by="Saving.id"
    )
    plans: Mapped[list["Plan"]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan", order_by="Plan.id"
    )


class Debt(Base):
    __tablename__ = "debts"

    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("analyses.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    amount: Mapped[Decimal] = mapped_column(Money)
    interest_rate: Mapped[Decimal] = mapped_column(Numeric(8, 4))
    due_date: Mapped[date] = mapped_column(Date)

    analysis: Mapped[Analysis] = relationship(back_populates="debts")


class Saving(Base):
    __tablename__ = "savings"

    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("analyses.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    amount: Mapped[Decimal] = mapped_column(Money)

    analysis: Mapped[Analysis] = relationship(back_populates="savings")


class Plan(Base):
    __tablename__ = "plans"

    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("analyses.id", ondelete="CASCADE"), index=True)
    goal: Mapped[GoalType] = mapped_column(Enum(GoalType, native_enum=False, length=20))
    target_debt_id: Mapped[int | None] = mapped_column(ForeignKey("debts.id", ondelete="SET NULL"))
    # Goal details, stored as the JSON form of BuyingInfo / SavingGoal.
    purchase: Mapped[dict[str, Any] | None] = mapped_column(JsonType)
    saving_goal: Mapped[dict[str, Any] | None] = mapped_column(JsonType)
    status: Mapped[PlanStatus] = mapped_column(Enum(PlanStatus, native_enum=False, length=20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Written by the agent.
    name: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text)
    recommendations: Mapped[list[str]] = mapped_column(JsonType, default=list)
    steps: Mapped[list[str]] = mapped_column(JsonType, default=list)
    started_at: Mapped[date | None] = mapped_column(Date)
    completed_at: Mapped[date | None] = mapped_column(Date)

    analysis: Mapped[Analysis] = relationship(back_populates="plans")

    @property
    def currency(self) -> Currency:
        """Read by PlanOut: a plan is in the currency of its analysis."""
        return self.analysis.currency


class PasswordResetCode(Base):
    """A one-time code emailed to reset a password. Only its HMAC is stored, never the code."""

    __tablename__ = "password_reset_codes"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Wrong guesses against this code; past the limit it stops working.
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AgentUsage(Base):
    """One row per call to the agent (analysis, plan or statement), to enforce the daily limit.

    Kept in the database rather than in memory so the limit holds across server instances.
    """

    __tablename__ = "agent_usage"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Kept (set to NULL) when the account is deleted, so the global daily limit still counts its calls.
    user_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="SET NULL"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class KnowledgeChunk(Base):
    """A fragment of the knowledge base (backend/knowledge/*.md) with its embedding, for RAG."""

    __tablename__ = "knowledge_chunks"

    id: Mapped[int] = mapped_column(primary_key=True)
    # File the fragment comes from, relative to backend/knowledge/.
    source: Mapped[str] = mapped_column(String(200), index=True)
    title: Mapped[str] = mapped_column(String(300))
    content: Mapped[str] = mapped_column(Text)
    # sha256 of title + content: unchanged fragments are not embedded again.
    content_hash: Mapped[str] = mapped_column(String(64), unique=True)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS))
