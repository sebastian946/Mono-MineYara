"""Finds the knowledge-base fragments closest to a question (cosine distance in pgvector).

Retrieval is a bonus, never a requirement: when Voyage is not configured, the table is
empty or anything fails, `search` returns no fragments and the agent answers without them.
"""

import logging
from dataclasses import dataclass

from sqlalchemy import select

from db.db import get_session_factory
from db.tables import KnowledgeChunk
from rag import embeddings
from settings.settings import settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Fragment:
    source: str
    title: str
    content: str

    def as_text(self) -> str:
        return f"### {self.title}\n{self.content}"


def search(query: str, k: int | None = None) -> list[Fragment]:
    if not embeddings.is_enabled():
        return []
    try:
        [vector] = embeddings.embed([query], input_type="query")
        with get_session_factory()() as session:
            rows = session.scalars(
                select(KnowledgeChunk)
                .order_by(KnowledgeChunk.embedding.cosine_distance(vector))
                .limit(k or settings.RAG_TOP_K)
            )
            return [Fragment(row.source, row.title, row.content) for row in rows]
    except Exception:
        logger.warning("Knowledge search failed; the agent will answer without it", exc_info=True)
        return []
