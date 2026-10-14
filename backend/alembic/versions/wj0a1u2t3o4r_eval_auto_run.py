"""A suite can run itself after every change to its agent.

Revision ID: wj0a1u2t3o4r
Revises: wi9c0a1s2e3i
Create Date: 2026-10-14
"""
from alembic import op


revision = "wj0a1u2t3o4r"
down_revision = "wi9c0a1s2e3i"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE eval_suites ADD COLUMN IF NOT EXISTS auto_run BOOLEAN NOT NULL DEFAULT false")
    op.execute("CREATE INDEX IF NOT EXISTS idx_eval_suites_auto_run ON eval_suites (agent_id) WHERE auto_run")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_eval_suites_auto_run")
    op.execute("ALTER TABLE eval_suites DROP COLUMN IF EXISTS auto_run")
