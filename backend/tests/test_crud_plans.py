from datetime import date
from decimal import Decimal

import pytest

from db import crud
from models.models import Currency, PlanCreate, PlanStatus


@pytest.fixture
def debt_plan(session, analysis, plan_feedback):
    data = PlanCreate(analysis_id=analysis.id, goal="debt", target_debt_id=analysis.debts[0].id)
    return crud.create_plan(session, data, plan_feedback)


def test_create_debt_plan(debt_plan, analysis):
    assert debt_plan.analysis_id == analysis.id
    assert debt_plan.target_debt_id == analysis.debts[0].id
    assert debt_plan.status is PlanStatus.pending
    assert (debt_plan.name, debt_plan.steps, debt_plan.recommendations) == ("Plan", ["s1", "s2"], ["r1"])
    assert debt_plan.started_at is None and debt_plan.completed_at is None


def test_create_purchase_plan_keeps_the_purchase(session, analysis, plan_feedback):
    data = PlanCreate(
        analysis_id=analysis.id,
        goal="purchase",
        purchase={"name": "Carro", "price": "12000.75", "timeframe_months": 24},
    )
    stored = crud.get_plan(session, crud.create_plan(session, data, plan_feedback).id)
    assert stored.purchase.name == "Carro"
    assert stored.purchase.price == Decimal("12000.75")
    assert stored.purchase.timeframe_months == 24


def test_create_saving_plan_keeps_the_goal(session, analysis, plan_feedback):
    data = PlanCreate(
        analysis_id=analysis.id,
        goal="saving",
        saving_goal={"name": "Fondo", "target_amount": "9000", "target_date": "2028-06-01"},
    )
    stored = crud.get_plan(session, crud.create_plan(session, data, plan_feedback).id)
    assert stored.saving_goal.target_amount == Decimal("9000")
    assert stored.saving_goal.target_date == date(2028, 6, 1)


def test_create_plan_for_a_missing_analysis(session, plan_feedback):
    with pytest.raises(crud.NotFoundError):
        crud.create_plan(session, PlanCreate(analysis_id=999, goal="income"), plan_feedback)


def test_create_plan_for_a_debt_outside_the_analysis(session, analysis, plan_feedback):
    data = PlanCreate(analysis_id=analysis.id, goal="debt", target_debt_id=999)
    with pytest.raises(crud.NotFoundError):
        crud.create_plan(session, data, plan_feedback)


def test_create_plan_on_someone_elses_analysis(session, analysis, other_account, plan_feedback):
    data = PlanCreate(analysis_id=analysis.id, goal="income")
    with pytest.raises(crud.NotFoundError):
        crud.create_plan(session, data, plan_feedback, user_id=other_account.id)


def test_get_plan_only_for_its_owner(session, debt_plan, account, other_account):
    assert crud.get_plan(session, debt_plan.id, user_id=account.id) == debt_plan
    assert crud.get_plan(session, debt_plan.id, user_id=other_account.id) is None
    assert crud.get_plan(session, 999) is None


def test_list_plans(session, analysis, debt_plan, account, other_account, plan_feedback):
    second = crud.create_plan(session, PlanCreate(analysis_id=analysis.id, goal="income"), plan_feedback)
    assert [plan.id for plan in crud.list_plans(session, analysis.id)] == [second.id, debt_plan.id]
    assert crud.list_plans(session, analysis.id, user_id=other_account.id) == []
    assert len(crud.list_plans_for_user(session, account.id)) == 2
    assert crud.list_plans_for_user(session, other_account.id) == []


def test_plan_status_stamps_the_dates(session, debt_plan):
    started = crud.update_plan_status(session, debt_plan.id, PlanStatus.in_progress)
    assert started.started_at == date.today() and started.completed_at is None

    completed = crud.update_plan_status(session, debt_plan.id, PlanStatus.completed)
    assert completed.started_at == date.today() and completed.completed_at == date.today()

    reset = crud.update_plan_status(session, debt_plan.id, PlanStatus.pending)
    assert reset.started_at is None and reset.completed_at is None


def test_update_plan_status_only_for_its_owner(session, debt_plan, other_account):
    with pytest.raises(crud.NotFoundError):
        crud.update_plan_status(session, debt_plan.id, PlanStatus.completed, user_id=other_account.id)


def test_delete_plan(session, debt_plan):
    assert crud.delete_plan(session, debt_plan.id) is True
    assert crud.get_plan(session, debt_plan.id) is None
    assert crud.delete_plan(session, debt_plan.id) is False


def test_deleting_the_analysis_removes_its_plans(session, analysis, debt_plan):
    crud.delete_analysis(session, analysis.id)
    assert crud.get_plan(session, debt_plan.id) is None


def test_plan_takes_the_currency_of_its_analysis(session, account, analysis_data, plan_feedback):
    in_euros = crud.create_analysis(session, account.id, analysis_data.model_copy(update={"currency": Currency.EUR}))
    plan = crud.create_plan(session, PlanCreate(analysis_id=in_euros.id, goal="income"), plan_feedback)
    assert in_euros.currency is Currency.EUR
    assert crud.get_plan(session, plan.id).currency is Currency.EUR
