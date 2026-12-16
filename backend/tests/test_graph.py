"""The agent graphs, with a fake model in place of Claude (no network, no cost)."""

import json
from datetime import datetime

import pytest

from graph import llm_graph
from models.models import AnalysisFeedback, AnalysisOut, AnalysisStatus, PlanCreate, PlanFeedback

ANSWERS = {
    AnalysisFeedback: AnalysisFeedback(score=40, summary="Resumen", recommendations=["a"]),
    PlanFeedback: PlanFeedback(name="Plan", description="d", recommendations=["r"], steps=["s1"]),
}


class FakeLLM:
    """Stands in for ChatAnthropic: records what it was asked and returns a canned answer."""

    def __init__(self, wrong_answer: bool = False):
        self.wrong_answer = wrong_answer
        self.calls = []

    def with_structured_output(self, schema, **kwargs):
        fake = self

        class Structured:
            def invoke(self, messages):
                fake.calls.append((schema, kwargs, messages))
                return {"not": "a model"} if fake.wrong_answer else ANSWERS[schema]

        return Structured()


@pytest.fixture
def fake_llm(monkeypatch):
    fake = FakeLLM()
    monkeypatch.setattr(llm_graph, "get_llm", lambda: fake)
    return fake


def user_json(fake: FakeLLM) -> dict:
    """The JSON the model received inside the <user_input> tags."""
    content = fake.calls[-1][2][1].content
    assert content.startswith("<user_input>") and content.endswith("</user_input>")
    return json.loads(content.removeprefix("<user_input>").removesuffix("</user_input>"))


def test_analysis_graph_returns_the_feedback(fake_llm, analysis_data):
    result = llm_graph.analysis_graph.invoke({"create_analysis": analysis_data})
    assert result["analysis_feedback"] == ANSWERS[AnalysisFeedback]


def test_analysis_graph_sends_rules_task_and_user_data(fake_llm, analysis_data):
    llm_graph.analysis_graph.invoke({"create_analysis": analysis_data})
    schema, kwargs, messages = fake_llm.calls[-1]
    assert schema is AnalysisFeedback and kwargs == {"method": "json_schema"}
    assert llm_graph.SYSTEM_RULES in messages[0].content
    assert llm_graph.ANALYSIS_PROMPT in messages[0].content
    sent = user_json(fake_llm)
    assert sent["monthly_income"] == "3000"
    # The agent is told which currency the amounts are in.
    assert sent["currency"] == "COP" and '"currency"' in llm_graph.ANALYSIS_PROMPT
    assert [debt["name"] for debt in sent["debts"]] == ["Tarjeta", "Carro"]


def test_plan_graph_sends_the_analysis_diagnosis_and_the_goal(fake_llm, analysis_data):
    analysis = AnalysisOut(
        **analysis_data.model_dump(exclude={"debts"}),
        debts=[{"id": 7, **analysis_data.debts[0].model_dump()}],
        id=1,
        user_id=1,
        status=AnalysisStatus.completed,
        created_at=datetime(2026, 12, 1),
        score=40,
        summary="Resumen",
    )
    plan = PlanCreate(analysis_id=1, goal="debt", target_debt_id=7)

    result = llm_graph.plan_graph.invoke({"analysis": analysis, "plan_create": plan})

    assert result["plan_feedback"] == ANSWERS[PlanFeedback]
    assert llm_graph.PLAN_PROMPT in fake_llm.calls[-1][2][0].content
    sent = user_json(fake_llm)
    assert sent["plan_request"] == {"analysis_id": 1, "goal": "debt", "target_debt_id": 7}
    assert sent["analysis"]["deficit"] == "400.50"
    assert sent["analysis"]["debt_level"] == "moderate"
    assert sent["analysis"]["debts"][0]["id"] == 7


def test_unexpected_model_answer_is_an_error(monkeypatch, analysis_data):
    monkeypatch.setattr(llm_graph, "get_llm", lambda: FakeLLM(wrong_answer=True))
    with pytest.raises(TypeError):
        llm_graph.analysis_graph.invoke({"create_analysis": analysis_data})


def test_statement_graph_attaches_the_pdf(monkeypatch):
    from models.models import StatementExtraction

    extraction = StatementExtraction(
        currency=None, period_start=None, period_end=None, monthly_income=1, monthly_expenses=1,
        monthly_debt_payments=0, expense_categories=[], debt_payments=[], findings=[], description="d",
    )
    fake = FakeLLM()
    ANSWERS[StatementExtraction] = extraction
    monkeypatch.setattr(llm_graph, "get_llm", lambda: fake)

    assert llm_graph.run_statement(b"%PDF-1.7 x", "pdf", "COP") == extraction
    schema, _, messages = fake.calls[-1]
    assert schema is StatementExtraction and llm_graph.STATEMENT_PROMPT in messages[0].content
    document, text_block = messages[1].content
    assert document["type"] == "document" and document["source"]["media_type"] == "application/pdf"
    assert text_block["text"].startswith("<user_input>") and "COP" in text_block["text"]

    llm_graph.run_statement("fecha,valor\n2026-11-01,100\n".encode(), "csv")
    content = fake.calls[-1][2][1].content
    assert isinstance(content, str) and "2026-11-01,100" in content
