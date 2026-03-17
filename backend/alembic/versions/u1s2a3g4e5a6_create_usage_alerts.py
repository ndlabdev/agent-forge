"""create usage_alerts table

Revision ID: u1s2a3g4e5a6
Revises: k5l6m7n8o9p0
Create Date: 2026-03-17
"""
from alembic import op
import sqlalchemy as sa

revision = "u1s2a3g4e5a6"
down_revision = "k5l6m7n8o9p0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "usage_alerts",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("low_credit_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("low_credit_threshold", sa.Integer(), server_default=sa.text("20"), nullable=False),
        sa.Column("monthly_budget_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("monthly_budget_limit", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("alert_in_app", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("alert_email", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("last_low_credit_alert_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("last_budget_alert_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", name="uq_usage_alerts_user"),
    )
    op.create_index("idx_usage_alerts_user", "usage_alerts", ["user_id"])


def downgrade() -> None:
    op.drop_index("idx_usage_alerts_user")
    op.drop_table("usage_alerts")
