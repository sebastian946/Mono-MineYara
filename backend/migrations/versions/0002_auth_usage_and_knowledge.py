"""Token versions, agent usage (daily limit) and the RAG knowledge base (pgvector).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        # Managed databases (Render, Railway, Neon...) allow this extension; it also ships in pgvector/pgvector.
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.add_column("accounts", sa.Column("token_version", sa.Integer(), server_default="0", nullable=False))

    op.create_table(
        "agent_usage",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_agent_usage_user_id", "agent_usage", ["user_id"])
    op.create_index("ix_agent_usage_created_at", "agent_usage", ["created_at"])

    op.create_table(
        "knowledge_chunks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source", sa.String(200), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("embedding", Vector(1024), nullable=False),
    )
    op.create_index("ix_knowledge_chunks_source", "knowledge_chunks", ["source"])


def downgrade() -> None:
    op.drop_table("knowledge_chunks")
    op.drop_table("agent_usage")
    op.drop_column("accounts", "token_version")
