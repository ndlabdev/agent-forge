"""Memory gets walls: kinds, an owner's notes, and the old run copies set aside.

Until now every successful run was copied into ``agent_memories`` and recalled
for whoever asked next. Those copies become ``kind = 'legacy'`` — never
recalled again, kept 30 days so an owner can turn one into a note. New rows
default to ``legacy`` too: anything written without saying what it is can
never be shared by accident. A row about a person must name who it is about,
and only such a row may (checked by the database).

The HNSW index goes: recall now reads at most a few hundred rows of one agent
(one person's, or the owner's notes), which an exact scan over the new
(agent_id, kind, subject_key) index does faster and without missing rows.

Revision ID: we5m6e7m8o9r
Revises: wd4v5e6r7s8n
Create Date: 2026-10-13
"""
from alembic import op


revision = "we5m6e7m8o9r"
down_revision = "wd4v5e6r7s8n"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE agents ADD COLUMN IF NOT EXISTS memory_notes BOOLEAN NOT NULL DEFAULT false")
    op.execute("ALTER TABLE agents ADD COLUMN IF NOT EXISTS memory_people BOOLEAN NOT NULL DEFAULT false")

    op.execute("""
        ALTER TABLE agent_memories
          ADD COLUMN IF NOT EXISTS kind VARCHAR(10) NOT NULL DEFAULT 'legacy',
          ADD COLUMN IF NOT EXISTS subject_key VARCHAR(64),
          ADD COLUMN IF NOT EXISTS subject_label VARCHAR(100),
          ADD COLUMN IF NOT EXISTS pinned BOOLEAN NOT NULL DEFAULT false,
          ADD COLUMN IF NOT EXISTS source VARCHAR(10) NOT NULL DEFAULT 'run',
          ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          ADD COLUMN IF NOT EXISTS last_used_at TIMESTAMPTZ,
          ADD COLUMN IF NOT EXISTS expires_at TIMESTAMPTZ
    """)
    # Every row already here is a copy of a run: set aside, gone in 30 days.
    op.execute("UPDATE agent_memories SET kind = 'legacy', expires_at = now() + interval '30 days' WHERE expires_at IS NULL")
    op.execute("""
        DO $$ BEGIN
          ALTER TABLE agent_memories ADD CONSTRAINT ck_agent_memories_kind
            CHECK (kind IN ('note', 'person', 'legacy'));
          ALTER TABLE agent_memories ADD CONSTRAINT ck_agent_memories_subject
            CHECK ((kind = 'person') = (subject_key IS NOT NULL));
        EXCEPTION WHEN duplicate_object THEN NULL; END $$
    """)
    with op.get_context().autocommit_block():
        op.execute("CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_agent_memories_scope "
                   "ON agent_memories (agent_id, kind, subject_key)")
        op.execute("CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_agent_memories_expires "
                   "ON agent_memories (expires_at) WHERE expires_at IS NOT NULL")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_agent_memories_embedding")
        # Same column as idx_agent_memories_run (partial) — one is enough.
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_agent_memories_run_id")


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_agent_memories_scope")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_agent_memories_expires")
        op.execute("CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_agent_memories_run_id ON agent_memories (run_id)")
        op.execute("CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_agent_memories_embedding "
                   "ON agent_memories USING hnsw (embedding vector_cosine_ops)")
    op.execute("ALTER TABLE agent_memories DROP CONSTRAINT IF EXISTS ck_agent_memories_subject, "
               "DROP CONSTRAINT IF EXISTS ck_agent_memories_kind")
    for col in ("kind", "subject_key", "subject_label", "pinned", "source", "updated_at", "last_used_at", "expires_at"):
        op.execute(f"ALTER TABLE agent_memories DROP COLUMN IF EXISTS {col}")
    op.execute("ALTER TABLE agents DROP COLUMN IF EXISTS memory_people, DROP COLUMN IF EXISTS memory_notes")
