"""Who a run is talking to, for memory about that person.

``runs.memory_subject`` is a keyed hash naming the person a run talks to —
set only where that person is known for certain (signed in to the web app);
NULL everywhere else, and then nothing about anyone is read or written.

Revision ID: wf6p7e8o9p0l
Revises: we5m6e7m8o9r
Create Date: 2026-10-14
"""
from alembic import op


revision = "wf6p7e8o9p0l"
down_revision = "we5m6e7m8o9r"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE runs ADD COLUMN IF NOT EXISTS memory_subject VARCHAR(64)")


def downgrade() -> None:
    op.execute("ALTER TABLE runs DROP COLUMN IF EXISTS memory_subject")
