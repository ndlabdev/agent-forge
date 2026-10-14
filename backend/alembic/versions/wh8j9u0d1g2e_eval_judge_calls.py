"""Judge calls an eval made, for its bill.

Revision ID: wh8j9u0d1g2e
Revises: wg7e8v9a0l1q
Create Date: 2026-10-14
"""
from alembic import op


revision = "wh8j9u0d1g2e"
down_revision = "wg7e8v9a0l1q"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Calls paid by the platform (the judge ran on a platform key); billed when the eval ends.
    op.execute("ALTER TABLE eval_runs ADD COLUMN IF NOT EXISTS judge_calls INTEGER NOT NULL DEFAULT 0")


def downgrade() -> None:
    op.execute("ALTER TABLE eval_runs DROP COLUMN IF EXISTS judge_calls")
