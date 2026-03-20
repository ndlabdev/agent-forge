"""create alert rules tables

Revision ID: a1l2e3r4t5s6
Revises: m1c2p3s4e5r6
Create Date: 2026-03-19
"""
from alembic import op
import sqlalchemy as sa

revision = "a1l2e3r4t5s6"
down_revision = "m1c2p3s4e5r6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "alert_rules",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agent_id", sa.String(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("metric", sa.String(30), nullable=False),
        sa.Column("operator", sa.String(5), nullable=False),
        sa.Column("threshold", sa.Float(), nullable=False),
        sa.Column("window_minutes", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("cooldown_minutes", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("channel_in_app", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("channel_email", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("last_triggered_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("idx_alert_rules_user_id", "alert_rules", ["user_id"])
    op.create_index(
        "idx_alert_rules_user_active", "alert_rules",
        ["user_id", "created_at"],
        postgresql_where="is_active = true",
    )
    op.create_index(
        "idx_alert_rules_agent", "alert_rules",
        ["agent_id"],
        postgresql_where="agent_id IS NOT NULL",
    )

    op.create_table(
        "alert_events",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("rule_id", sa.String(), sa.ForeignKey("alert_rules.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agent_id", sa.String(), sa.ForeignKey("agents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("metric", sa.String(30), nullable=False),
        sa.Column("metric_value", sa.Float(), nullable=False),
        sa.Column("threshold", sa.Float(), nullable=False),
        sa.Column("operator", sa.String(5), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("idx_alert_events_user_created_id", "alert_events", ["user_id", "created_at", "id"])
    op.create_index("idx_alert_events_rule", "alert_events", ["rule_id"])
    op.create_index(
        "idx_alert_events_agent", "alert_events",
        ["agent_id"],
        postgresql_where="agent_id IS NOT NULL",
    )


def downgrade() -> None:
    op.drop_index("idx_alert_events_agent", table_name="alert_events")
    op.drop_index("idx_alert_events_rule", table_name="alert_events")
    op.drop_index("idx_alert_events_user_created_id", table_name="alert_events")
    op.drop_table("alert_events")
    op.drop_index("idx_alert_rules_agent", table_name="alert_rules")
    op.drop_index("idx_alert_rules_user_active", table_name="alert_rules")
    op.drop_index("idx_alert_rules_user_id", table_name="alert_rules")
    op.drop_table("alert_rules")
