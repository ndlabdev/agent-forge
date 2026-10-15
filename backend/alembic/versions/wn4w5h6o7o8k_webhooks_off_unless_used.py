"""Webhooks that were never used are turned off.

Opening the Webhooks tab used to create an active trigger URL; most were never
called and have no callback. Their URLs stop working until enabled again.

Revision ID: wn4w5h6o7o8k
Revises: wm3s4c5h6e7d
Create Date: 2026-10-15

"""
from alembic import op

revision = "wn4w5h6o7o8k"
down_revision = "wm3s4c5h6e7d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE agent_webhooks SET is_active = false "
        "WHERE is_active AND coalesce(total_triggers, 0) = 0 AND callback_url IS NULL"
    )


def downgrade() -> None:
    # Which ones were turned off isn't recorded; nothing is turned back on.
    pass
