"""Shared test setup.

The tests never touch the real database, Claude or LangSmith:
- the database is SQLite in memory, recreated for every test (set TEST_DATABASE_URL to run
  the same tests against a real PostgreSQL, as the CI pipeline does);
- the model is replaced by a fake wherever a graph is exercised.
"""

import os

# Settings are read when the backend modules are imported, so this must run first.
# Real environment variables win over the .env file: tracing is forced off and the
# required settings get placeholder values when no .env exists (as in CI).
os.environ["LANGSMITH_TRACING"] = "false"
# RAG off: the agent never calls Voyage from tests.
os.environ["VOYAGE_API_KEY"] = ""
# Tests never send email.
os.environ["RESEND_API_KEY"] = ""
os.environ["SMTP_HOST"] = ""
for _name, _value in {
    "DB_NAME": "test",
    "DB_HOST": "localhost",
    "DB_USERNAME": "test",
    "DB_PASSWORD": "test",
    "API_AUTH_KEY": "test-key-that-is-long-enough-to-sign-tokens",
}.items():
    os.environ.setdefault(_name, _value)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import db.tables  # noqa: F401  (registers the tables on Base)
from db import crud
from db.db import Base, get_session
from main import app
from routes import limits
from models.models import AccountCreate, AccountOut, AnalysisCreate, AnalysisOut, PlanFeedback


@pytest.fixture
def session():
    """A database session on a clean, empty database."""
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        engine = create_engine(url)
        # knowledge_chunks has a pgvector column; the migrations create the extension in real databases.
        with engine.begin() as connection:
            connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    else:
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as db_session:
        yield db_session
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture(autouse=True)
def reset_limits():
    """The in-memory limits (login, register, password reset): start every test with none used."""
    for limiter in vars(limits).values():
        if isinstance(limiter, limits.SlidingWindowLimiter):
            limiter.clear()


@pytest.fixture
def client(session):
    """HTTP client for the API, wired to the test database instead of the real one.

    It does not run the app's startup hook, so nothing connects to PostgreSQL.
    """
    app.dependency_overrides[get_session] = lambda: session
    yield TestClient(app)
    app.dependency_overrides.clear()


def make_account(session: Session, email: str = "ana@example.com") -> AccountOut:
    return crud.create_account(
        session,
        AccountCreate(full_name="Ana", email=email, password="secreta123", location="Bogota"),
    )


@pytest.fixture
def account(session) -> AccountOut:
    return make_account(session)


@pytest.fixture
def other_account(session) -> AccountOut:
    return make_account(session, email="otro@example.com")


@pytest.fixture
def analysis_data() -> AnalysisCreate:
    """Income 3000, expenses 2500.50, debt payments 900: a 400.50 deficit and 30% of income on debt."""
    return AnalysisCreate.model_validate(
        {
            "monthly_income": "3000",
            "monthly_expenses": "2500.50",
            "monthly_debt_payments": "900",
            "description": "No me alcanza el dinero",
            "debts": [
                {"name": "Tarjeta", "amount": "1200.50", "interest_rate": "28.5", "due_date": "2027-01-15"},
                {"name": "Carro", "amount": "8000", "interest_rate": "12", "due_date": "2029-06-01"},
            ],
            "savings": [{"name": "Fondo", "amount": "300"}],
        }
    )


@pytest.fixture
def analysis(session, account, analysis_data) -> AnalysisOut:
    return crud.create_analysis(session, account.id, analysis_data)


@pytest.fixture
def plan_feedback() -> PlanFeedback:
    return PlanFeedback(name="Plan", description="Descripcion", recommendations=["r1"], steps=["s1", "s2"])
