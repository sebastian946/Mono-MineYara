"""Password reset by emailed code: the whole flow, its limits, and what it never reveals."""

from datetime import timedelta

import pytest

from db import crud
from db.tables import PasswordResetCode
from routes import router as router_module
from settings.settings import settings

from tests.test_api import ANA, agent, auth, login  # noqa: F401  (shared fixtures)


@pytest.fixture
def outbox(monkeypatch):
    """Captures the emails the API would send."""
    sent = []
    monkeypatch.setattr(router_module, "send_email", lambda to, subject, body: sent.append((to, subject, body)))
    return sent


def code_from(outbox) -> str:
    body = outbox[-1][2]
    return next(word for word in body.split() if word.isdigit() and len(word) == 6)


def request_code(client, email=ANA["email"]):
    return client.post("/api/password-reset/request", json={"email": email})


def confirm(client, code, password="clave-nueva-1", email=ANA["email"]):
    return client.post("/api/password-reset/confirm", json={"email": email, "code": code, "password": password})


def test_reset_flow_sets_the_password_and_signs_in(client, auth, outbox):
    assert request_code(client).status_code == 202
    assert len(outbox) == 1 and outbox[0][0] == ANA["email"]
    response = confirm(client, code_from(outbox))
    assert response.status_code == 200
    fresh = {"Authorization": f"Bearer {response.json()['access_token']}"}
    assert client.get("/api/account", headers=fresh).status_code == 200
    # The old session is signed out, the old password is gone, the new one works.
    assert client.get("/api/account", headers=auth).status_code == 401
    assert client.post("/api/login", json={"email": ANA["email"], "password": ANA["password"]}).status_code == 401
    assert client.post("/api/login", json={"email": ANA["email"], "password": "clave-nueva-1"}).status_code == 200


def test_unknown_email_gets_the_same_answer_and_no_email(client, auth, outbox):
    known = request_code(client)
    unknown = request_code(client, "nadie@example.com")
    assert (unknown.status_code, unknown.json()) == (known.status_code, known.json())
    assert [to for to, _, _ in outbox] == [ANA["email"]]
    assert confirm(client, "123456", email="nadie@example.com").status_code == 400


def test_a_code_works_only_once(client, auth, outbox):
    request_code(client)
    code = code_from(outbox)
    assert confirm(client, code).status_code == 200
    assert confirm(client, code, password="otra-clave-2").status_code == 400


def test_a_new_code_cancels_the_previous_one(client, auth, outbox):
    request_code(client)
    first = code_from(outbox)
    request_code(client)
    second = code_from(outbox)
    if first != second:
        assert confirm(client, first).status_code == 400
    assert confirm(client, second).status_code == 200


def test_a_code_dies_after_too_many_wrong_guesses(client, auth, outbox):
    request_code(client)
    code = code_from(outbox)
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(settings.PASSWORD_RESET_MAX_ATTEMPTS):
        assert confirm(client, wrong).status_code == 400
    assert confirm(client, code).status_code == 400


def test_an_expired_code_is_rejected(client, auth, outbox, session):
    request_code(client)
    code = code_from(outbox)
    reset = session.query(PasswordResetCode).one()
    reset.expires_at = reset.expires_at - timedelta(hours=1)
    session.commit()
    assert confirm(client, code).status_code == 400


def test_the_code_is_never_stored(client, auth, outbox, session):
    request_code(client)
    assert session.query(PasswordResetCode).one().code_hash != code_from(outbox)


def test_requests_are_limited_per_email(client, auth, outbox):
    for _ in range(settings.PASSWORD_RESET_REQUESTS_PER_HOUR):
        assert request_code(client).status_code == 202
    assert request_code(client).status_code == 429
    assert len(outbox) == settings.PASSWORD_RESET_REQUESTS_PER_HOUR


def test_wrong_codes_are_limited_per_address(client, auth, outbox):
    for i in range(settings.PASSWORD_RESET_MAX_ATTEMPTS * 4):
        confirm(client, f"{i:06d}", email=f"u{i}@example.com")
    assert confirm(client, "123456").status_code == 429


def test_bad_input_is_rejected(client):
    assert confirm(client, "12345").status_code == 422
    assert confirm(client, "abcdef").status_code == 422
    assert confirm(client, "123456", password="corta").status_code == 422


def test_a_reset_unlocks_a_login_blocked_by_failures(client, auth, outbox):
    for _ in range(settings.LOGIN_MAX_FAILURES):
        client.post("/api/login", json={"email": ANA["email"], "password": "incorrecta"})
    request_code(client)
    assert confirm(client, code_from(outbox)).status_code == 200
    assert client.post("/api/login", json={"email": ANA["email"], "password": "clave-nueva-1"}).status_code == 200


def test_crud_reset_for_an_unknown_email(session):
    assert crud.create_password_reset_code(session, "nadie@example.com", timedelta(minutes=5)) is None


def test_without_smtp_production_never_logs_the_code(monkeypatch, caplog):
    from services import email
    from settings.settings import Environment

    monkeypatch.setattr(settings, "SMTP_HOST", None)
    monkeypatch.setattr(settings, "RESEND_API_KEY", None)
    monkeypatch.setattr(settings, "ENVIRONMENT", Environment.production)
    with caplog.at_level("INFO"):
        email.send_email("ana@example.com", "Asunto", "Tu código es 482913")
    assert "482913" not in caplog.text and "ana@example.com" not in caplog.text


def test_without_smtp_development_logs_the_email_to_try_the_flow(monkeypatch, caplog):
    from services import email

    monkeypatch.setattr(settings, "SMTP_HOST", None)
    monkeypatch.setattr(settings, "RESEND_API_KEY", None)
    with caplog.at_level("INFO"):
        email.send_email("ana@example.com", "Asunto", "Tu código es 482913")
    assert "482913" in caplog.text


def test_resend_sends_the_email_over_its_http_api(monkeypatch):
    import json

    from pydantic import SecretStr

    from services import email

    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return b'{"id": "1"}'

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["auth"] = request.get_header("Authorization")
        captured["payload"] = json.loads(request.data)
        return FakeResponse()

    monkeypatch.setattr(settings, "RESEND_API_KEY", SecretStr("re_test"))
    monkeypatch.setattr(settings, "EMAIL_FROM", "Yara <no-reply@example.com>")
    monkeypatch.setattr(email.urllib.request, "urlopen", fake_urlopen)
    email.send_email("ana@example.com", "Asunto", "Tu código es 482913")

    assert captured["url"] == email.RESEND_URL
    assert captured["auth"] == "Bearer re_test"
    assert captured["payload"] == {
        "from": "Yara <no-reply@example.com>",
        "to": ["ana@example.com"],
        "subject": "Asunto",
        "text": "Tu código es 482913",
    }


def test_a_failing_provider_is_logged_not_raised(monkeypatch, caplog):
    from pydantic import SecretStr

    from services import email

    def failing_urlopen(request, timeout):
        raise OSError("network down")

    monkeypatch.setattr(settings, "RESEND_API_KEY", SecretStr("re_test"))
    monkeypatch.setattr(email.urllib.request, "urlopen", failing_urlopen)
    email.send_email("ana@example.com", "Asunto", "Tu código es 482913")
    assert "Could not send an email" in caplog.text
