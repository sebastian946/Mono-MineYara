"""Embeddings for RAG, from Voyage AI (Anthropic has no embeddings API).

Documents and queries are embedded with different `input_type`s, as Voyage recommends.
"""

from functools import lru_cache
from typing import Literal

import voyageai

from db.tables import EMBEDDING_DIMENSIONS
from settings.settings import settings

# Voyage accepts up to 1,000 texts per request; smaller batches keep each one well under its token limit.
BATCH_SIZE = 64


def is_enabled() -> bool:
    return settings.VOYAGE_API_KEY is not None and bool(settings.VOYAGE_API_KEY.get_secret_value())


@lru_cache
def get_client() -> voyageai.Client:
    if not is_enabled():
        raise RuntimeError("VOYAGE_API_KEY is not set")
    assert settings.VOYAGE_API_KEY is not None
    return voyageai.Client(api_key=settings.VOYAGE_API_KEY.get_secret_value(), max_retries=2, timeout=30)


def embed(texts: list[str], input_type: Literal["document", "query"]) -> list[list[float]]:
    vectors: list[list[float]] = []
    for start in range(0, len(texts), BATCH_SIZE):
        result = get_client().embed(
            texts[start : start + BATCH_SIZE],
            model=settings.VOYAGE_MODEL,
            input_type=input_type,
            output_dimension=EMBEDDING_DIMENSIONS,
        )
        vectors.extend([list(map(float, vector)) for vector in result.embeddings])
    return vectors
