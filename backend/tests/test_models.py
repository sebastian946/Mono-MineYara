"""Validation and the computed diagnosis of the Pydantic models."""

from datetime import datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from models.models import (
    AccountCreate,
    AnalysisOut,
    AnalysisStatus,
    DebtInfo,
    DebtLevel,
    PlanCreate,
)


def make_analysis(income: str, expenses: str = "0", debt_payments: str = "0", debts=()) -> AnalysisOut:
    return AnalysisOut(
        id=1,
        user_id=1,
        status=AnalysisStatus.completed,
        created_at=datetime(2026, 12, 1),
        monthly_income=Decimal(income),
        monthly_expenses=Decimal(expenses),
        monthly_debt_payments=Decimal(debt_payments),
        description="x",
        debts=list(debts),
    )


def test_account_rejects_invalid_email():
    with pytest.raises(ValidationError):
        AccountCreate(full_name="Ana", email="no-es-un-email", password="secreta123", location="x")


def test_account_rejects_short_password():
    with pytest.raises(ValidationError):
        AccountCreate(full_name="Ana", email="ana@example.com", password="1234567", location="x")


def test_account_password_is_hidden_when_printed():
    account = AccountCreate(full_name="Ana", email="ana@example.com", password="secreta123", location="x")
    assert "secreta123" not in repr(account)


def test_debt_rejects_negative_amount():
    with pytest.raises(ValidationError):
        DebtInfo(name="x", amount=Decimal("-1"), interest_rate=Decimal("1"), due_date="2027-01-01")


def test_total_debt_is_the_sum_of_the_debts():
    debts = [
        {"id": 1, "name": "a", "amount": "1200.50", "interest_rate": "1", "due_date": "2027-01-01"},
        {"id": 2, "name": "b", "amount": "800", "interest_rate": "1", "due_date": "2027-01-01"},
    ]
    assert make_analysis("1000", debts=debts).total_debt == Decimal("2000.50")


def test_deficit_when_spending_more_than_income():
    analysis = make_analysis("3000", expenses="2500", debt_payments="900")
    assert analysis.monthly_balance == Decimal("-400")
    assert analysis.deficit == Decimal("400")


def test_no_deficit_when_money_is_left():
    analysis = make_analysis("3000", expenses="1500")
    assert analysis.monthly_balance == Decimal("1500")
    assert analysis.deficit == Decimal("0")


@pytest.mark.parametrize(
    ("debt_payments", "level"),
    [
        ("0", DebtLevel.low),
        ("599", DebtLevel.low),
        ("600", DebtLevel.moderate),  # exactly 20%
        ("1049", DebtLevel.moderate),
        ("1050", DebtLevel.high),  # exactly 35%
        ("1499", DebtLevel.high),
        ("1500", DebtLevel.critical),  # exactly 50%
        ("3000", DebtLevel.critical),
    ],
)
def test_debt_level_thresholds(debt_payments, level):
    assert make_analysis("3000", debt_payments=debt_payments).debt_level is level


def test_debt_level_without_income():
    assert make_analysis("0").debt_to_income_ratio is None
    assert make_analysis("0").debt_level is DebtLevel.low
    assert make_analysis("0", debt_payments="50").debt_level is DebtLevel.critical


def test_purchase_plan_requires_the_purchase():
    with pytest.raises(ValidationError):
        PlanCreate(analysis_id=1, goal="purchase")
    plan = PlanCreate(analysis_id=1, goal="purchase", purchase={"name": "Carro", "price": "12000", "timeframe_months": 24})
    assert plan.purchase.timeframe_months == 24


def test_saving_plan_requires_the_saving_goal():
    with pytest.raises(ValidationError):
        PlanCreate(analysis_id=1, goal="saving")
    assert PlanCreate(analysis_id=1, goal="saving", saving_goal={"name": "Fondo", "target_amount": "5000"})


def test_debt_and_income_plans_need_no_details():
    assert PlanCreate(analysis_id=1, goal="debt").target_debt_id is None
    assert PlanCreate(analysis_id=1, goal="income")
