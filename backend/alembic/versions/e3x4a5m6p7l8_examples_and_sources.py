"""Learned Examples + knowledge citations.

- agent_examples: curated past runs used as dynamic few-shot examples
  (replaces fine-tuning's "learn from your best runs"); vector(1536) + HNSW.
- runs.sources / chat_messages.sources: knowledge sources the answer cites
  (nullable JSONB, metadata-only ALTER on existing tables).

Revision ID: e3x4a5m6p7l8
Revises: d1r2o3p4f5t6
Create Date: 2026-10-02
"""
from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql


revision = "e3x4a5m6p7l8"
down_revision = "d1r2o3p4f5t6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_examples",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("agent_id", sa.String(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("run_id", sa.String(), sa.ForeignKey("runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("task", sa.Text(), nullable=False),
        sa.Column("approach", sa.Text(), nullable=True),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("embedding", Vector(1536), nullable=True),
        sa.Column("embedding_model", sa.String(100), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("idx_agent_examples_agent", "agent_examples", ["agent_id", "created_at"])
    op.create_index(
        "uq_agent_examples_agent_run", "agent_examples", ["agent_id", "run_id"],
        unique=True, postgresql_where=sa.text("run_id IS NOT NULL"),
    )
    op.execute("CREATE INDEX idx_agent_examples_embedding ON agent_examples USING hnsw (embedding vector_cosine_ops)")

    op.add_column("runs", sa.Column("sources", postgresql.JSONB(), nullable=True))
    op.add_column("chat_messages", sa.Column("sources", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("chat_messages", "sources")
    op.drop_column("runs", "sources")
    op.drop_table("agent_examples")
