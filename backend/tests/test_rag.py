"""RAG: splitting the knowledge base, and passing what is retrieved to the agent (no Voyage calls)."""

from datetime import datetime

import pytest

from graph import llm_graph
from models.models import AnalysisFeedback, AnalysisOut, AnalysisStatus, PlanCreate, PlanFeedback
from rag import ingest, retriever

from tests.test_graph import FakeLLM


def test_split_markdown_makes_one_chunk_per_section():
    text = "# Deudas\n\nIntro ignorada\n\n## Avalancha\nPagar la más cara.\n\n## Vacía\n\n## Bola de nieve\nLa más pequeña.\n"
    chunks = ingest.split_markdown("deudas.md", text)
    assert [(c.title, c.content) for c in chunks] == [
        ("Deudas — Avalancha", "Pagar la más cara."),
        ("Deudas — Bola de nieve", "La más pequeña."),
    ]
    assert chunks[0].content_hash != chunks[1].content_hash


def test_the_knowledge_base_loads_and_skips_the_readme():
    chunks = ingest.load_chunks()
    assert len(chunks) >= 20
    assert all(chunk.source != "README.md" for chunk in chunks)
    # Every fragment must make sense alone: a title and some text.
    assert all(chunk.title and len(chunk.content) > 80 for chunk in chunks)
    assert len({chunk.content_hash for chunk in chunks}) == len(chunks)


def test_search_returns_nothing_without_voyage():
    assert retriever.search("deudas") == []


@pytest.fixture
def fake_llm(monkeypatch):
    fake = FakeLLM()
    monkeypatch.setattr(llm_graph, "get_llm", lambda: fake)
    return fake


def test_retrieved_knowledge_goes_in_the_system_message(fake_llm, analysis_data, monkeypatch):
    queries = []

    def search(query):
        queries.append(query)
        return ["### Fondo de emergencia — Cuánto ahorrar\n3 a 6 meses de gastos."]

    monkeypatch.setattr(llm_graph, "search_knowledge", search)
    result = llm_graph.analysis_graph.invoke({"create_analysis": analysis_data})
    assert result["analysis_feedback"] == AnalysisFeedback(score=40, summary="Resumen", recommendations=["a"])
    system = fake_llm.calls[-1][2][0].content
    assert "<knowledge>" in system and "3 a 6 meses de gastos." in system
    # The user's data stays in the user message, never mixed into the knowledge.
    assert "<knowledge>" not in fake_llm.calls[-1][2][1].content
    assert "Tarjeta" in queries[0] and "déficit" in queries[0]


def test_without_knowledge_the_prompt_has_no_knowledge_block(fake_llm, analysis_data):
    llm_graph.analysis_graph.invoke({"create_analysis": analysis_data})
    assert "<knowledge>" not in fake_llm.calls[-1][2][0].content


def test_plan_query_follows_the_goal(fake_llm, analysis_data, monkeypatch):
    queries = []
    monkeypatch.setattr(llm_graph, "search_knowledge", lambda q: queries.append(q) or [])
    analysis = AnalysisOut(
        **analysis_data.model_dump(exclude={"debts"}),
        id=1,
        user_id=1,
        status=AnalysisStatus.completed,
        created_at=datetime(2026, 12, 1),
    )
    plan = PlanCreate(analysis_id=1, goal="purchase", purchase={"name": "Moto", "price": "9000", "timeframe_months": 12})
    result = llm_graph.plan_graph.invoke({"analysis": analysis, "plan_create": plan})
    assert isinstance(result["plan_feedback"], PlanFeedback)
    assert "comprar Moto en 12 meses" in queries[0]
