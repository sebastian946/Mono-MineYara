import pytest

from db import crud
from db.tables import Account
from models.models import AccountCreate, AccountUpdate
from tests.conftest import make_account


def test_create_account_stores_a_hash_not_the_password(session):
    created = make_account(session)
    stored = session.get(Account, created.id)
    assert stored.password_hash != "secreta123"
    assert "secreta123" not in stored.password_hash


def test_create_account_normalizes_the_email(session):
    created = crud.create_account(
        session,
        AccountCreate(full_name="Ana", email="  Ana@Example.COM ", password="secreta123", location="x"),
    )
    assert created.email == "ana@example.com"


def test_create_account_rejects_a_repeated_email(session, account):
    with pytest.raises(crud.EmailAlreadyRegisteredError):
        make_account(session, email="ANA@example.com")


def test_get_account(session, account):
    assert crud.get_account(session, account.id) == account
    assert crud.get_account(session, 999) is None


def test_get_account_by_email(session, account):
    assert crud.get_account_by_email(session, "ANA@example.com") == account
    assert crud.get_account_by_email(session, "nadie@example.com") is None


def test_authenticate_account(session, account):
    assert crud.authenticate_account(session, "ana@example.com", "secreta123") == account
    assert crud.authenticate_account(session, "ana@example.com", "incorrecta") is None
    assert crud.authenticate_account(session, "nadie@example.com", "secreta123") is None


def test_update_account_changes_only_what_was_sent(session, account):
    updated = crud.update_account(session, account.id, AccountUpdate(location="Medellin"))
    assert updated.location == "Medellin"
    assert updated.full_name == account.full_name
    assert crud.authenticate_account(session, account.email, "secreta123") is not None


def test_update_account_password(session, account):
    assert crud.get_token_version(session, account.id) == 0
    crud.update_account(session, account.id, AccountUpdate(password="nuevaclave1", current_password="secreta123"))
    assert crud.authenticate_account(session, account.email, "nuevaclave1") is not None
    assert crud.authenticate_account(session, account.email, "secreta123") is None
    # Older login tokens stop working.
    assert crud.get_token_version(session, account.id) == 1


def test_update_account_password_with_a_wrong_current_one(session, account):
    with pytest.raises(crud.InvalidPasswordError):
        crud.update_account(session, account.id, AccountUpdate(password="nuevaclave1", current_password="mala-clave"))
    assert crud.authenticate_account(session, account.email, "secreta123") is not None
    assert crud.get_token_version(session, account.id) == 0


def test_agent_usage_is_counted_per_account(session, account, other_account):
    crud.record_agent_usage(session, account.id, "analysis")
    crud.record_agent_usage(session, account.id, "plan")
    crud.record_agent_usage(session, other_account.id, "statement")
    assert crud.count_agent_usage(session, account.id) == 2
    assert crud.count_agent_usage(session, other_account.id) == 1


def test_update_missing_account(session):
    with pytest.raises(crud.NotFoundError):
        crud.update_account(session, 999, AccountUpdate(location="x"))


def test_delete_account(session, account):
    assert crud.delete_account(session, account.id) is True
    assert crud.get_account(session, account.id) is None
    assert crud.delete_account(session, account.id) is False


def test_delete_account_removes_its_analyses(session, account, analysis):
    crud.delete_account(session, account.id)
    assert crud.get_analysis(session, analysis.id) is None
