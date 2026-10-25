"""Run alerts: failures and time-outs by default, not every success
(docs/AGENTS_UI_PLAN.md §9, Q7).

A settings row equal to the old defaults in every field (all three events,
in-app only) is one nobody chose: its "on success" turns off. Any row that
differs was changed by its user and stays as it is.

Revision ID: mn0n1o2t3i4f
Revises: ag1t2r3a4s5h
Create Date: 2026-10-25

"""
import sqlalchemy as sa
from alembic import op

revision = "mn0n1o2t3i4f"
down_revision = "ag1t2r3a4s5h"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("notification_settings", "on_success", server_default=sa.false())
    op.execute(
        "UPDATE notification_settings SET on_success = false "
        "WHERE on_success AND on_failure AND on_timeout AND channel_in_app "
        "AND NOT channel_email AND NOT channel_push"
    )


def downgrade() -> None:
    # Which rows were turned off isn't kept; only the default goes back.
    op.alter_column("notification_settings", "on_success", server_default=sa.true())
