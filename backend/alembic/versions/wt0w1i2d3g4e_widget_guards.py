"""Widget guards: the action tools visitors may use, a daily message cap, and
per-day usage counted in the database.

Revision ID: wt0w1i2d3g4e
Revises: ws9i0d1e2m3p
Create Date: 2026-10-15

"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "wt0w1i2d3g4e"
down_revision = "ws9i0d1e2m3p"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Kept out of `config`, which the public widget endpoint returns.
    op.add_column("agent_widgets", sa.Column("visitor_tools", JSONB, nullable=False, server_default="[]"))
    op.add_column("agent_widgets", sa.Column("daily_limit", sa.Integer(), nullable=False, server_default="500"))
    op.create_table(
        "widget_usage",
        sa.Column("widget_id", sa.String(), sa.ForeignKey("agent_widgets.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("messages", sa.Integer(), nullable=False, server_default="0"),
        # The owner is told once at 80% and once at the cap, each day.
        sa.Column("notified", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_table("widget_usage")
    op.drop_column("agent_widgets", "daily_limit")
    op.drop_column("agent_widgets", "visitor_tools")
