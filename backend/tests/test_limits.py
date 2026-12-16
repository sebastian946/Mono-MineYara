"""Abuse limits: body sizes, login lockout, agent concurrency and the global daily cap."""

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from db import crud
from routes import limits
from settings.settings import settings

from tests.test_api import ANALYSIS, agent, auth, other_auth  # noqa: F401  (fixtures shared with the API tests)


# --- body size ---------------------------------------------------------------

def test_a_declared_oversized_body_is_refused_before_login(client):
    # No token: the size is checked before anything reads the body or the credentials.
    response = client.post(
        "/api/statements",
        content=b"x",
        headers={"Content-Length": str(50 * 1024 * 1024), "Content-Type": "multipart/form-data; boundary=x"},
    )
    assert response.status_code == 413


def test_a_streamed_oversized_upload_is_cut_off(client):
    def chunks():
        for _ in range(12):
            yield b"0" * (1024 * 1024)

    response = client.post(
        "/api/statements", content=chunks(), headers={"Content-Type": "multipart/form-data; boundary=x"}
    )
    assert response.status_code == 413


def test_json_bodies_have_a_smaller_limit(client, auth):
    huge = {**ANALYSIS, "description": "x" * (settings.MAX_JSON_KB * 1024 + 1)}
    assert client.post("/api/analyses", json=huge, headers=auth).status_code == 413


def test_ordinary_bodies_pass(client, auth):
    assert client.post("/api/analyses", json=ANALYSIS, headers=auth).status_code == 201


# --- login lockout -------------------------------------------------------------

def test_a_blocked_email_stays_open_to_addresses_that_did_not_fail():
    for _ in range(settings.LOGIN_MAX_FAILURES):
        limits.record_login_failure("ana@example.com", "203.0.113.9")
    assert limits.login_is_blocked("ana@example.com", "203.0.113.9")
    # The owner, from another address, can still log in.
    assert not limits.login_is_blocked("ana@example.com", "198.51.100.7")
    # Until that address fails on it too.
    limits.record_login_failure("ana@example.com", "198.51.100.7")
    assert limits.login_is_blocked("ana@example.com", "198.51.100.7")


def test_an_address_with_many_failures_is_blocked_for_every_email():
    for i in range(settings.LOGIN_MAX_FAILURES * 4):
        limits.record_login_failure(f"u{i}@example.com", "203.0.113.9")
    assert limits.login_is_blocked("nueva@example.com", "203.0.113.9")


def test_ipv6_clients_are_keyed_by_their_64_block():
    def request(host):
        return SimpleNamespace(client=SimpleNamespace(host=host))

    assert limits.client_ip(request("2001:db8:1:2:aaaa::1")) == limits.client_ip(request("2001:db8:1:2:bbbb::9"))
    assert limits.client_ip(request("2001:db8:1:2::1")) != limits.client_ip(request("2001:db8:1:3::1"))
    assert limits.client_ip(request("203.0.113.9")) == "203.0.113.9"


def test_the_limiter_forgets_idle_keys(monkeypatch):
    monkeypatch.setattr(limits, "SWEEP_EVERY", 3)
    limiter = limits.SlidingWindowLimiter(5, window_seconds=0)
    for i in range(4):
        limiter.hit(f"key{i}")
    assert len(limiter._events) <= 1


# --- agent concurrency ---------------------------------------------------------

def test_one_agent_call_at_a_time_per_account(monkeypatch):
    monkeypatch.setattr(settings, "AGENT_CONCURRENCY_PER_ACCOUNT", 1)
    with limits.agent_slot(1):
        with pytest.raises(HTTPException) as busy:
            with limits.agent_slot(1):
                pass
        assert busy.value.status_code == 429
        with limits.agent_slot(2):
            pass
    with limits.agent_slot(1):
        pass


def test_the_service_caps_agent_calls_running_at_once(monkeypatch):
    monkeypatch.setattr(settings, "AGENT_CONCURRENCY", 2)
    with limits.agent_slot(1), limits.agent_slot(2):
        with pytest.raises(HTTPException) as busy:
            with limits.agent_slot(3):
                pass
        assert busy.value.status_code == 503
    with limits.agent_slot(3):
        pass


# --- global daily cap ------------------------------------------------------------

def test_the_global_daily_cap_covers_every_account(client, auth, other_auth, monkeypatch):
    monkeypatch.setattr(settings, "GLOBAL_DAILY_AGENT_LIMIT", 1)
    assert client.post("/api/analyses", json=ANALYSIS, headers=auth).status_code == 201
    assert client.post("/api/analyses", json=ANALYSIS, headers=other_auth).status_code == 503


def test_deleting_the_account_does_not_reset_the_global_count(session, account):
    crud.record_agent_usage(session, account.id, "analysis")
    crud.delete_account(session, account.id)
    assert crud.count_agent_usage(session, None) == 1
