"""create agent_widgets table

Revision ID: w1d2g3t4e5m6
Revises: s1e2c3r4e5t6
Create Date: 2026-04-07
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "w1d2g3t4e5m6"
down_revision = "s1e2c3r4e5t6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_widgets",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("agent_id", sa.String(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("widget_key", sa.String(), unique=True, nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("allowed_domains", postgresql.JSONB(), server_default="[]", nullable=False),
        sa.Column("config", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("total_conversations", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_conversation_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_index("idx_widgets_agent_user", "agent_widgets", ["agent_id", "user_id"])
    op.create_index("idx_widgets_widget_key", "agent_widgets", ["widget_key"], unique=True)
    op.create_index(
        "idx_widgets_active", "agent_widgets", ["widget_key"],
        postgresql_where="is_active = true",
    )


def downgrade() -> None:
    op.drop_index("idx_widgets_active", table_name="agent_widgets")
    op.drop_index("idx_widgets_widget_key", table_name="agent_widgets")
    op.drop_index("idx_widgets_agent_user", table_name="agent_widgets")
    op.drop_table("agent_widgets")
