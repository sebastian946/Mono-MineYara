"""The HTTP layer: routes, login tokens and ownership, with a fake agent in place of Claude."""

from datetime import datetime, timedelta, timezone

import jwt
import pytest

from graph import llm_graph
from models.models import (
    AnalysisFeedback,
    Currency,
    PlanFeedback,
    StatementCategory,
    StatementDebtPayment,
    StatementExtraction,
)
from routes.auth import ALGORITHM
from settings.settings import settings

ANA = {"full_name": "Ana", "email": "ana@example.com", "password": "secreta123", "location": "Bogota"}
OTHER = {"full_name": "Otro", "email": "otro@example.com", "password": "secreta123", "location": "Cali"}

ANALYSIS = {
    "monthly_income": "3000",
    "monthly_expenses": "2500.50",
    "monthly_debt_payments": "900",
    "description": "No me alcanza el dinero",
    "debts": [{"name": "Tarjeta", "amount": "1200.50", "interest_rate": "28.5", "due_date": "2027-01-15"}],
    "savings": [{"name": "Fondo", "amount": "300"}],
}


class FakeAgent:
    """Replaces the calls to Claude: counts them and can be told to fail."""

    def __init__(self):
        self.fail = False
        self.analysis_calls = 0
        self.plan_calls = 0

    def run_analysis(self, data):
        self.analysis_calls += 1
        if self.fail:
            raise RuntimeError("model unavailable")
        return AnalysisFeedback(score=40, summary="Resumen", recommendations=["a", "b"])

    def run_plan(self, analysis, plan):
        self.plan_calls += 1
        if self.fail:
            raise RuntimeError("model unavailable")
        return PlanFeedback(name="Plan", description="d", recommendations=["r"], steps=["s1", "s2"])


@pytest.fixture(autouse=True)
def agent(monkeypatch):
    fake = FakeAgent()
    monkeypatch.setattr(llm_graph, "run_analysis", fake.run_analysis)
    monkeypatch.setattr(llm_graph, "run_plan", fake.run_plan)
    return fake


def login(client, user) -> dict:
    """Register the user if needed, log in and return the Authorization header."""
    client.post("/api/register", json=user)
    response = client.post("/api/login", json={"email": user["email"], "password": user["password"]})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def auth(client) -> dict:
    return login(client, ANA)


@pytest.fixture
def other_auth(client) -> dict:
    return login(client, OTHER)


@pytest.fixture
def analysis(client, auth) -> dict:
    response = client.post("/api/analyses", json=ANALYSIS, headers=auth)
    assert response.status_code == 201
    return response.json()


@pytest.fixture
def plan(client, auth, analysis) -> dict:
    body = {"analysis_id": analysis["id"], "goal": "debt", "target_debt_id": analysis["debts"][0]["id"]}
    response = client.post("/api/plans", json=body, headers=auth)
    assert response.status_code == 201
    return response.json()


# --- basics -----------------------------------------------------------------

def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_docs_are_served(client):
    assert client.get("/openapi.json").status_code == 200


# --- accounts and login -----------------------------------------------------

def test_register_returns_the_account_without_the_password(client):
    response = client.post("/api/register", json=ANA)
    assert response.status_code == 201
    assert response.json() == {"id": response.json()["id"], "full_name": "Ana", "email": "ana@example.com", "location": "Bogota"}


def test_register_rejects_invalid_data(client):
    assert client.post("/api/register", json={**ANA, "email": "no-es-un-email"}).status_code == 422
    assert client.post("/api/register", json={**ANA, "password": "123"}).status_code == 422


def test_register_rejects_a_repeated_email(client):
    client.post("/api/register", json=ANA)
    assert client.post("/api/register", json={**ANA, "email": "ANA@example.com"}).status_code == 409


def test_login_rejects_wrong_credentials(client):
    client.post("/api/register", json=ANA)
    assert client.post("/api/login", json={"email": ANA["email"], "password": "incorrecta"}).status_code == 401
    assert client.post("/api/login", json={"email": "nadie@example.com", "password": "secreta123"}).status_code == 401


def test_account_returns_the_logged_in_user(client, auth):
    response = client.get("/api/account", headers=auth)
    assert response.status_code == 200
    assert response.json()["email"] == "ana@example.com"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/account"),
        ("patch", "/api/account"),
        ("delete", "/api/account"),
        ("post", "/api/analyses"),
        ("get", "/api/analyses"),
        ("get", "/api/analyses/1"),
        ("delete", "/api/analyses/1"),
        ("get", "/api/analyses/1/plans"),
        ("post", "/api/plans"),
        ("get", "/api/plans"),
        ("get", "/api/plans/1"),
        ("patch", "/api/plans/1/status"),
        ("delete", "/api/plans/1"),
    ],
)
def test_routes_require_a_token(client, method, path):
    assert client.request(method, path).status_code == 401
    assert client.request(method, path, headers={"Authorization": "Bearer not-a-token"}).status_code == 401


def test_expired_and_forged_tokens_are_rejected(client, auth):
    account_id = client.get("/api/account", headers=auth).json()["id"]
    key = settings.API_AUTH_KEY.get_secret_value()
    expired = jwt.encode(
        {"sub": str(account_id), "exp": datetime.now(timezone.utc) - timedelta(minutes=1)}, key, algorithm=ALGORITHM
    )
    forged = jwt.encode(
        {"sub": str(account_id), "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
        "another-secret-key-that-is-not-the-real-one",
        algorithm=ALGORITHM,
    )
    for token in (expired, forged):
        assert client.get("/api/account", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_update_account(client, auth):
    response = client.patch(
        "/api/account",
        json={"location": "Medellin", "password": "nuevaclave1", "current_password": ANA["password"]},
        headers=auth,
    )
    assert response.status_code == 200
    assert response.json()["location"] == "Medellin" and response.json()["full_name"] == "Ana"
    assert client.post("/api/login", json={"email": ANA["email"], "password": "nuevaclave1"}).status_code == 200
    assert client.post("/api/login", json={"email": ANA["email"], "password": ANA["password"]}).status_code == 401


def test_password_change_needs_the_current_password(client, auth):
    change = {"password": "nuevaclave1"}
    assert client.patch("/api/account", json=change, headers=auth).status_code == 422
    wrong = {**change, "current_password": "no-es-esta"}
    assert client.patch("/api/account", json=wrong, headers=auth).status_code == 403
    # The password did not change.
    assert client.post("/api/login", json={"email": ANA["email"], "password": ANA["password"]}).status_code == 200


def test_password_change_signs_out_older_tokens(client, auth):
    change = {"password": "nuevaclave1", "current_password": ANA["password"]}
    assert client.patch("/api/account", json=change, headers=auth).status_code == 200
    assert client.get("/api/account", headers=auth).status_code == 401
    fresh = login(client, {**ANA, "password": "nuevaclave1"})
    assert client.get("/api/account", headers=fresh).status_code == 200


def test_profile_change_keeps_the_session(client, auth):
    assert client.patch("/api/account", json={"location": "Cali"}, headers=auth).status_code == 200
    assert client.get("/api/account", headers=auth).status_code == 200


def test_token_without_version_is_rejected(client, auth):
    account_id = client.get("/api/account", headers=auth).json()["id"]
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"sub": str(account_id), "iat": now, "exp": now + timedelta(hours=1)},
        settings.API_AUTH_KEY.get_secret_value(),
        algorithm=ALGORITHM,
    )
    assert client.get("/api/account", headers={"Authorization": f"Bearer {token}"}).status_code == 401


# --- abuse limits -----------------------------------------------------------

def test_login_is_blocked_after_repeated_failures(client):
    client.post("/api/register", json=ANA)
    for _ in range(settings.LOGIN_MAX_FAILURES):
        assert client.post("/api/login", json={"email": ANA["email"], "password": "incorrecta"}).status_code == 401
    # Even the right password is refused while the email is blocked.
    response = client.post("/api/login", json={"email": ANA["email"], "password": ANA["password"]})
    assert response.status_code == 429


def test_a_successful_login_resets_the_failures(client):
    client.post("/api/register", json=ANA)
    for _ in range(settings.LOGIN_MAX_FAILURES - 1):
        client.post("/api/login", json={"email": ANA["email"], "password": "incorrecta"})
    assert client.post("/api/login", json={"email": ANA["email"], "password": ANA["password"]}).status_code == 200
    assert client.post("/api/login", json={"email": ANA["email"], "password": "incorrecta"}).status_code == 401
    assert client.post("/api/login", json={"email": ANA["email"], "password": ANA["password"]}).status_code == 200


def test_register_is_limited_per_address(client):
    for i in range(settings.REGISTER_MAX_PER_HOUR):
        assert client.post("/api/register", json={**ANA, "email": f"u{i}@example.com"}).status_code == 201
    assert client.post("/api/register", json={**ANA, "email": "otra@example.com"}).status_code == 429


def test_agent_calls_have_a_daily_limit(client, auth, agent, monkeypatch):
    monkeypatch.setattr(settings, "DAILY_AGENT_LIMIT", 2)
    assert client.post("/api/analyses", json=ANALYSIS, headers=auth).status_code == 201
    agent.fail = True
    # A failed call is billed too, so it counts.
    assert client.post("/api/analyses", json=ANALYSIS, headers=auth).status_code == 502
    assert client.post("/api/analyses", json=ANALYSIS, headers=auth).status_code == 429
    assert agent.analysis_calls == 2


def test_the_daily_limit_is_per_account(client, auth, other_auth, monkeypatch):
    monkeypatch.setattr(settings, "DAILY_AGENT_LIMIT", 1)
    assert client.post("/api/analyses", json=ANALYSIS, headers=auth).status_code == 201
    assert client.post("/api/analyses", json=ANALYSIS, headers=other_auth).status_code == 201


def test_oversized_input_is_rejected_before_the_agent(client, auth, agent):
    too_long = {**ANALYSIS, "description": "x" * 2001}
    too_many = {**ANALYSIS, "debts": ANALYSIS["debts"] * 31}
    too_big = {**ANALYSIS, "monthly_income": "1" + "0" * 13}
    for body in (too_long, too_many, too_big):
        assert client.post("/api/analyses", json=body, headers=auth).status_code == 422
    assert client.post("/api/register", json={**OTHER, "password": "x" * 129}).status_code == 422
    assert agent.analysis_calls == 0


def test_delete_account_invalidates_its_token(client, auth, analysis):
    assert client.delete("/api/account", headers=auth).status_code == 204
    assert client.get("/api/account", headers=auth).status_code == 401
    assert client.post("/api/login", json={"email": ANA["email"], "password": ANA["password"]}).status_code == 401


# --- analyses ---------------------------------------------------------------

def test_create_analysis_returns_the_diagnosis(analysis, agent):
    assert agent.analysis_calls == 1
    assert analysis["status"] == "completed"
    assert (analysis["score"], analysis["summary"], analysis["recommendations"]) == (40, "Resumen", ["a", "b"])
    assert (analysis["deficit"], analysis["debt_level"], analysis["total_debt"]) == ("400.50", "moderate", "1200.50")
    assert analysis["debts"][0]["id"] and analysis["savings"][0]["name"] == "Fondo"


def test_create_analysis_when_the_agent_fails(client, auth, agent):
    agent.fail = True
    assert client.post("/api/analyses", json=ANALYSIS, headers=auth).status_code == 502
    stored = client.get("/api/analyses", headers=auth).json()
    assert [item["status"] for item in stored] == ["failed"]


def test_create_analysis_rejects_invalid_data(client, auth, agent):
    assert client.post("/api/analyses", json={**ANALYSIS, "monthly_income": "-1"}, headers=auth).status_code == 422
    assert agent.analysis_calls == 0


def test_list_and_get_analyses(client, auth, analysis):
    assert [item["id"] for item in client.get("/api/analyses", headers=auth).json()] == [analysis["id"]]
    assert client.get(f"/api/analyses/{analysis['id']}", headers=auth).json() == analysis
    assert client.get("/api/analyses/999", headers=auth).status_code == 404


def test_analyses_are_private(client, analysis, other_auth):
    assert client.get("/api/analyses", headers=other_auth).json() == []
    assert client.get(f"/api/analyses/{analysis['id']}", headers=other_auth).status_code == 404
    assert client.get(f"/api/analyses/{analysis['id']}/plans", headers=other_auth).status_code == 404
    assert client.delete(f"/api/analyses/{analysis['id']}", headers=other_auth).status_code == 404


def test_delete_analysis(client, auth, analysis, plan):
    assert client.delete(f"/api/analyses/{analysis['id']}", headers=auth).status_code == 204
    assert client.get(f"/api/analyses/{analysis['id']}", headers=auth).status_code == 404
    assert client.get(f"/api/plans/{plan['id']}", headers=auth).status_code == 404


# --- plans ------------------------------------------------------------------

def test_create_plan_returns_what_the_agent_wrote(plan, analysis, agent):
    assert agent.plan_calls == 1
    assert plan["analysis_id"] == analysis["id"] and plan["goal"] == "debt"
    assert plan["target_debt_id"] == analysis["debts"][0]["id"]
    assert (plan["name"], plan["steps"], plan["status"]) == ("Plan", ["s1", "s2"], "pending")


def test_create_purchase_plan(client, auth, analysis):
    body = {
        "analysis_id": analysis["id"],
        "goal": "purchase",
        "purchase": {"name": "Carro", "price": "12000.75", "timeframe_months": 24},
    }
    response = client.post("/api/plans", json=body, headers=auth)
    assert response.status_code == 201
    assert response.json()["purchase"] == {"name": "Carro", "price": "12000.75", "timeframe_months": 24}


def test_create_plan_rejects_bad_requests_without_calling_the_agent(client, auth, analysis, agent):
    missing_analysis = {"analysis_id": 999, "goal": "income"}
    foreign_debt = {"analysis_id": analysis["id"], "goal": "debt", "target_debt_id": 999}
    purchase_without_details = {"analysis_id": analysis["id"], "goal": "purchase"}
    assert client.post("/api/plans", json=missing_analysis, headers=auth).status_code == 404
    assert client.post("/api/plans", json=foreign_debt, headers=auth).status_code == 404
    assert client.post("/api/plans", json=purchase_without_details, headers=auth).status_code == 422
    assert agent.plan_calls == 0


def test_create_plan_on_someone_elses_analysis(client, analysis, other_auth, agent):
    body = {"analysis_id": analysis["id"], "goal": "income"}
    assert client.post("/api/plans", json=body, headers=other_auth).status_code == 404
    assert agent.plan_calls == 0


def test_create_plan_needs_a_completed_analysis(client, auth, agent):
    agent.fail = True
    client.post("/api/analyses", json=ANALYSIS, headers=auth)
    failed_id = client.get("/api/analyses", headers=auth).json()[0]["id"]
    agent.fail = False
    assert client.post("/api/plans", json={"analysis_id": failed_id, "goal": "income"}, headers=auth).status_code == 409
    assert agent.plan_calls == 0


def test_create_plan_when_the_agent_fails_stores_nothing(client, auth, analysis, agent):
    agent.fail = True
    body = {"analysis_id": analysis["id"], "goal": "income"}
    assert client.post("/api/plans", json=body, headers=auth).status_code == 502
    assert client.get("/api/plans", headers=auth).json() == []


def test_list_and_get_plans(client, auth, analysis, plan):
    assert [item["id"] for item in client.get("/api/plans", headers=auth).json()] == [plan["id"]]
    assert [item["id"] for item in client.get(f"/api/analyses/{analysis['id']}/plans", headers=auth).json()] == [plan["id"]]
    assert client.get(f"/api/plans/{plan['id']}", headers=auth).json() == plan
    assert client.get("/api/plans/999", headers=auth).status_code == 404


def test_plans_are_private(client, plan, other_auth):
    assert client.get("/api/plans", headers=other_auth).json() == []
    assert client.get(f"/api/plans/{plan['id']}", headers=other_auth).status_code == 404
    assert client.patch(f"/api/plans/{plan['id']}/status", json={"status": "completed"}, headers=other_auth).status_code == 404
    assert client.delete(f"/api/plans/{plan['id']}", headers=other_auth).status_code == 404


def test_update_plan_status(client, auth, plan):
    response = client.patch(f"/api/plans/{plan['id']}/status", json={"status": "in_progress"}, headers=auth)
    assert response.status_code == 200
    assert response.json()["status"] == "in_progress" and response.json()["started_at"] is not None
    assert client.patch(f"/api/plans/{plan['id']}/status", json={"status": "volando"}, headers=auth).status_code == 422


def test_delete_plan(client, auth, plan):
    assert client.delete(f"/api/plans/{plan['id']}", headers=auth).status_code == 204
    assert client.get(f"/api/plans/{plan['id']}", headers=auth).status_code == 404
    assert client.delete(f"/api/plans/{plan['id']}", headers=auth).status_code == 404


# --- currency ---------------------------------------------------------------

def test_analysis_and_its_plans_are_in_the_chosen_currency(client, auth):
    analysis = client.post("/api/analyses", json={**ANALYSIS, "currency": "USD"}, headers=auth).json()
    assert analysis["currency"] == "USD"
    plan = client.post("/api/plans", json={"analysis_id": analysis["id"], "goal": "income"}, headers=auth).json()
    assert plan["currency"] == "USD"
    assert client.get(f"/api/plans/{plan['id']}", headers=auth).json()["currency"] == "USD"


def test_analysis_without_a_currency_uses_the_default(analysis, plan):
    assert analysis["currency"] == "COP" and plan["currency"] == "COP"


def test_create_analysis_rejects_an_unknown_currency(client, auth, agent):
    assert client.post("/api/analyses", json={**ANALYSIS, "currency": "XXX"}, headers=auth).status_code == 422
    assert agent.analysis_calls == 0


# --- retry ------------------------------------------------------------------

def test_retry_a_failed_analysis(client, auth, agent):
    agent.fail = True
    client.post("/api/analyses", json=ANALYSIS, headers=auth)
    failed = client.get("/api/analyses", headers=auth).json()[0]
    agent.fail = False
    response = client.post(f"/api/analyses/{failed['id']}/retry", headers=auth)
    assert response.status_code == 200
    assert response.json()["status"] == "completed" and response.json()["id"] == failed["id"]
    assert response.json()["debts"][0]["name"] == "Tarjeta"


def test_only_failed_analyses_can_be_retried(client, auth, other_auth, analysis):
    assert client.post(f"/api/analyses/{analysis['id']}/retry", headers=auth).status_code == 409
    assert client.post(f"/api/analyses/{analysis['id']}/retry", headers=other_auth).status_code == 404


# --- statements -------------------------------------------------------------

EXTRACTION = StatementExtraction(
    currency=Currency.COP,
    period_start=None,
    period_end=None,
    monthly_income=3500000,
    monthly_expenses=2100000.456,
    monthly_debt_payments=400000,
    expense_categories=[StatementCategory(name="Comida", monthly_amount=800000)],
    debt_payments=[StatementDebtPayment(name="Tarjeta Banco", monthly_amount=400000)],
    findings=["Gastas mucho en domicilios"],
    description="Gano bien pero no ahorro",
)


@pytest.fixture
def statement_agent(monkeypatch):
    calls = []

    def run_statement(content, kind, currency_hint=None):
        calls.append((content, kind, currency_hint))
        return EXTRACTION

    monkeypatch.setattr(llm_graph, "run_statement", run_statement)
    return calls


def test_read_a_pdf_statement(client, auth, statement_agent):
    pdf = b"%PDF-1.7\n fake statement"
    response = client.post(
        "/api/statements", files={"file": ("extracto.pdf", pdf, "application/pdf")}, data={"currency": "COP"}, headers=auth
    )
    assert response.status_code == 200
    body = response.json()
    assert body["monthly_income"] == "3500000.00" and body["monthly_expenses"] == "2100000.46"
    assert body["expense_categories"] == [{"name": "Comida", "monthly_amount": "800000.00"}]
    assert statement_agent == [(pdf, "pdf", "COP")]


def test_read_a_csv_statement(client, auth, statement_agent):
    csv = "fecha,detalle,valor\n2026-11-01,Nomina,3500000\n".encode()
    response = client.post("/api/statements", files={"file": ("x.csv", csv, "text/csv")}, headers=auth)
    assert response.status_code == 200
    assert statement_agent[0][1:] == ("csv", None)


def test_statement_type_is_decided_by_content(client, auth, statement_agent):
    # A binary file named .pdf is neither a PDF nor a text CSV.
    response = client.post("/api/statements", files={"file": ("x.pdf", b"\x89PNG\xff\xfe", "application/pdf")}, headers=auth)
    assert response.status_code == 415
    assert statement_agent == []


def test_statement_size_limits(client, auth, statement_agent, monkeypatch):
    monkeypatch.setattr(settings, "MAX_STATEMENT_MB", 1)
    big_pdf = b"%PDF-" + b"0" * (1024 * 1024)
    assert client.post("/api/statements", files={"file": ("x.pdf", big_pdf)}, headers=auth).status_code == 413
    big_csv = b"a," * (200 * 1024)
    assert client.post("/api/statements", files={"file": ("x.csv", big_csv)}, headers=auth).status_code == 413
    assert client.post("/api/statements", files={"file": ("x.csv", b"")}, headers=auth).status_code == 422
    assert statement_agent == []


def test_statement_needs_login_and_counts_toward_the_limit(client, auth, statement_agent, monkeypatch):
    pdf = {"file": ("x.pdf", b"%PDF-1.7", "application/pdf")}
    assert client.post("/api/statements", files=pdf).status_code == 401
    monkeypatch.setattr(settings, "DAILY_AGENT_LIMIT", 1)
    assert client.post("/api/statements", files=pdf, headers=auth).status_code == 200
    assert client.post("/api/statements", files=pdf, headers=auth).status_code == 429


def test_statement_agent_failure(client, auth, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(llm_graph, "run_statement", broken)
    pdf = {"file": ("x.pdf", b"%PDF-1.7", "application/pdf")}
    assert client.post("/api/statements", files=pdf, headers=auth).status_code == 502
