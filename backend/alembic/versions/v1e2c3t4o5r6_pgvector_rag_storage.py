"""RAG storage in Postgres: pgvector + accent-insensitive full-text search.

Replaces the external ChromaDB vector store (docs/RAG_REPLACES_FINE_TUNING_PLAN.md):

- extensions `vector` (pgvector) and `unaccent`;
- `f_unaccent(text)`: IMMUTABLE wrapper so unaccent can be used in generated
  columns / indexes (Vietnamese queries match with or without diacritics);
- `kb_chunks`: passage text + optional ingest-time context + embedding +
  generated `search_tsv` (simple config, unaccented), HNSW (cosine) and GIN
  indexes — hybrid search runs in one SQL statement;
- `agent_memories`: `embedding` / `embedding_model` / generated `search_tsv`
  replace the Chroma pointer `embedding_id`.

Dimensions follow settings.EMBEDDING_DIMENSIONS (1536). Existing memories and
KB documents are re-embedded by the `reindex_rag` task after this migration.

Revision ID: v1e2c3t4o5r6
Revises: w2a3i4t5a6p7
Create Date: 2026-10-02
"""
from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector


revision = "v1e2c3t4o5r6"
down_revision = "w2a3i4t5a6p7"
branch_labels = None
depends_on = None

_DIMS = 1536

_TSV_KB = "to_tsvector('simple', f_unaccent(coalesce(context, '') || ' ' || content))"
_TSV_MEMORY = "to_tsvector('simple', f_unaccent(content))"


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS unaccent")
    op.execute(
        """
        CREATE OR REPLACE FUNCTION f_unaccent(text) RETURNS text
        LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
        AS $$ SELECT public.unaccent('public.unaccent'::regdictionary, $1) $$
        """
    )

    # ── kb_chunks (new table → plain CREATE INDEX is fine) ──
    op.create_table(
        "kb_chunks",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("kb_id", sa.String(), sa.ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("doc_id", sa.String(), sa.ForeignKey("kb_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("context", sa.Text(), nullable=True),
        sa.Column("embedding", Vector(_DIMS), nullable=False),
        sa.Column("embedding_model", sa.String(100), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    op.execute(f"ALTER TABLE kb_chunks ADD COLUMN search_tsv tsvector GENERATED ALWAYS AS ({_TSV_KB}) STORED")
    op.create_index("idx_kb_chunks_kb", "kb_chunks", ["kb_id"])
    op.create_index("uq_kb_chunks_doc_index", "kb_chunks", ["doc_id", "chunk_index"], unique=True)
    op.execute("CREATE INDEX idx_kb_chunks_embedding ON kb_chunks USING hnsw (embedding vector_cosine_ops)")
    op.execute("CREATE INDEX idx_kb_chunks_tsv ON kb_chunks USING gin (search_tsv)")

    # ── agent_memories (existing table) ──
    op.add_column("agent_memories", sa.Column("embedding", Vector(_DIMS), nullable=True))
    op.add_column("agent_memories", sa.Column("embedding_model", sa.String(100), nullable=True))
    op.execute(f"ALTER TABLE agent_memories ADD COLUMN search_tsv tsvector GENERATED ALWAYS AS ({_TSV_MEMORY}) STORED")
    op.drop_column("agent_memories", "embedding_id")
    # MIGRATION_POLICY rule 1: indexes on an existing (potentially large)
    # table are built CONCURRENTLY outside the transaction.
    with op.get_context().autocommit_block():
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_agent_memories_embedding "
            "ON agent_memories USING hnsw (embedding vector_cosine_ops)"
        )
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_agent_memories_tsv "
            "ON agent_memories USING gin (search_tsv)"
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_agent_memories_tsv")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_agent_memories_embedding")
    op.add_column("agent_memories", sa.Column("embedding_id", sa.String(255), nullable=True))
    op.drop_column("agent_memories", "search_tsv")
    op.drop_column("agent_memories", "embedding_model")
    op.drop_column("agent_memories", "embedding")
    op.drop_table("kb_chunks")
    op.execute("DROP FUNCTION IF EXISTS f_unaccent(text)")
    # Extensions are left installed (harmless, and may be shared).
