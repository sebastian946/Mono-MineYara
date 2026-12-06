from decimal import Decimal

import pytest

from db import crud
from models.models import AnalysisCreate, AnalysisFeedback, AnalysisStatus, DebtLevel


def test_create_analysis_starts_pending_with_its_debts_and_savings(analysis, account):
    assert analysis.user_id == account.id
    assert analysis.status is AnalysisStatus.pending
    assert analysis.score is None and analysis.summary is None and analysis.recommendations == []
    assert [debt.name for debt in analysis.debts] == ["Tarjeta", "Carro"]
    assert all(debt.id for debt in analysis.debts)
    assert [saving.name for saving in analysis.savings] == ["Fondo"]


def test_stored_analysis_keeps_exact_amounts_and_diagnosis(session, analysis):
    stored = crud.get_analysis(session, analysis.id)
    assert stored.monthly_expenses == Decimal("2500.50")
    assert stored.total_debt == Decimal("9200.50")
    assert stored.deficit == Decimal("400.50")
    assert stored.debt_level is DebtLevel.moderate


def test_create_analysis_for_a_missing_account(session, analysis_data):
    with pytest.raises(crud.NotFoundError):
        crud.create_analysis(session, 999, analysis_data)


def test_get_analysis_only_for_its_owner(session, analysis, account, other_account):
    assert crud.get_analysis(session, analysis.id, user_id=account.id) == analysis
    assert crud.get_analysis(session, analysis.id, user_id=other_account.id) is None
    assert crud.get_analysis(session, 999) is None


def test_list_analyses_newest_first_and_per_user(session, analysis, account, other_account):
    second = crud.create_analysis(
        session,
        account.id,
        AnalysisCreate(monthly_income=Decimal("1"), monthly_expenses=Decimal("1"), description="otro"),
    )
    assert [item.id for item in crud.list_analyses(session, account.id)] == [second.id, analysis.id]
    assert crud.list_analyses(session, other_account.id) == []


def test_save_analysis_feedback_completes_the_analysis(session, analysis):
    feedback = AnalysisFeedback(score=40, summary="Resumen", recommendations=["a", "b"])
    saved = crud.save_analysis_feedback(session, analysis.id, feedback)
    assert saved.status is AnalysisStatus.completed
    assert (saved.score, saved.summary, saved.recommendations) == (40, "Resumen", ["a", "b"])
    assert crud.get_analysis(session, analysis.id) == saved


def test_save_analysis_feedback_only_for_its_owner(session, analysis, other_account):
    feedback = AnalysisFeedback(score=40, summary="Resumen", recommendations=[])
    with pytest.raises(crud.NotFoundError):
        crud.save_analysis_feedback(session, analysis.id, feedback, user_id=other_account.id)


def test_set_analysis_status(session, analysis):
    assert crud.set_analysis_status(session, analysis.id, AnalysisStatus.failed).status is AnalysisStatus.failed
    with pytest.raises(crud.NotFoundError):
        crud.set_analysis_status(session, 999, AnalysisStatus.failed)


def test_delete_analysis_only_for_its_owner(session, analysis, account, other_account):
    assert crud.delete_analysis(session, analysis.id, user_id=other_account.id) is False
    assert crud.delete_analysis(session, analysis.id, user_id=account.id) is True
    assert crud.get_analysis(session, analysis.id) is None
    assert crud.delete_analysis(session, analysis.id) is False
