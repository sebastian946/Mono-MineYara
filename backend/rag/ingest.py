"""Loads the knowledge base (backend/knowledge/*.md) into the knowledge_chunks table.

Run it from backend/ after changing the knowledge files (the container also runs it on start):

    uv run python -m rag.ingest

Each file is split into one fragment per `##` section. Only new or changed fragments are
embedded (and billed by Voyage); fragments whose text is gone are deleted.
"""

import hashlib
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, select

from db.db import get_session_factory
from db.tables import KnowledgeChunk
from rag import embeddings

logger = logging.getLogger(__name__)

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"


@dataclass(frozen=True)
class Chunk:
    source: str
    title: str
    content: str

    @property
    def content_hash(self) -> str:
        return hashlib.sha256(f"{self.title}\n{self.content}".encode()).hexdigest()


def split_markdown(source: str, text: str) -> list[Chunk]:
    """One chunk per `## ` section, titled "<document title> — <section>"."""
    doc_title_match = re.search(r"^# (.+)$", text, flags=re.MULTILINE)
    doc_title = doc_title_match.group(1).strip() if doc_title_match else source
    chunks = []
    for section in re.split(r"^## ", text, flags=re.MULTILINE)[1:]:
        heading, _, body = section.partition("\n")
        body = body.strip()
        if body:
            chunks.append(Chunk(source, f"{doc_title} — {heading.strip()}", body))
    return chunks


def load_chunks(directory: Path = KNOWLEDGE_DIR) -> list[Chunk]:
    chunks = []
    for path in sorted(directory.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        chunks.extend(split_markdown(path.name, path.read_text(encoding="utf-8")))
    return chunks


def ingest(directory: Path = KNOWLEDGE_DIR) -> tuple[int, int]:
    """Sync the table with the files. Returns (fragments added, fragments deleted)."""
    chunks = {chunk.content_hash: chunk for chunk in load_chunks(directory)}
    with get_session_factory()() as session:
        stored = set(session.scalars(select(KnowledgeChunk.content_hash)))
        new = [chunk for digest, chunk in chunks.items() if digest not in stored]
        gone = stored - chunks.keys()
        if new:
            vectors = embeddings.embed([f"{c.title}\n{c.content}" for c in new], input_type="document")
            session.add_all(
                KnowledgeChunk(
                    source=chunk.source,
                    title=chunk.title[:300],
                    content=chunk.content,
                    content_hash=chunk.content_hash,
                    embedding=vector,
                )
                for chunk, vector in zip(new, vectors, strict=True)
            )
        if gone:
            session.execute(delete(KnowledgeChunk).where(KnowledgeChunk.content_hash.in_(gone)))
        session.commit()
    return len(new), len(gone)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    if not embeddings.is_enabled():
        print("VOYAGE_API_KEY is not set: nothing to ingest, the agent will answer without RAG.")
    else:
        added, deleted = ingest()
        print(f"Knowledge base synced: {added} fragments added, {deleted} deleted.")
