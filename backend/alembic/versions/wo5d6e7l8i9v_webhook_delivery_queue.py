"""Webhook deliveries become a queue with retries; webhooks choose their run
sources and pause their callback after failing deliveries.

Revision ID: wo5d6e7l8i9v
Revises: wn4w5h6o7o8k
Create Date: 2026-10-15

"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "wo5d6e7l8i9v"
down_revision = "wn4w5h6o7o8k"
branch_labels = None
depends_on = None

DEFAULT_SOURCES = '["api", "batch", "schedule", "webhook", "widget", "mcp", "a2a"]'


def upgrade() -> None:
    # One row per delivery (of a run's end, or a test), its attempts on it.
    # Existing rows are finished deliveries.
    op.add_column("webhook_deliveries", sa.Column("state", sa.String(12), nullable=False, server_default="done"))
    op.add_column("webhook_deliveries", sa.Column("attempts", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("webhook_deliveries", sa.Column("next_attempt_at", sa.TIMESTAMP(timezone=True), nullable=True))
    op.add_column("webhook_deliveries", sa.Column("source", sa.String(12), nullable=True))
    op.create_index("idx_webhook_deliveries_open", "webhook_deliveries", ["state", "next_attempt_at"],
                    postgresql_where=sa.text("state IN ('pending', 'retrying', 'sending')"))
    op.create_index("idx_webhook_deliveries_created", "webhook_deliveries", ["created_at"])

    op.add_column("agent_webhooks", sa.Column("sources", JSONB, nullable=False, server_default=DEFAULT_SOURCES))
    op.add_column("agent_webhooks", sa.Column("consecutive_failures", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("agent_webhooks", sa.Column("callback_paused_reason", sa.String(300), nullable=True))


def downgrade() -> None:
    op.drop_column("agent_webhooks", "callback_paused_reason")
    op.drop_column("agent_webhooks", "consecutive_failures")
    op.drop_column("agent_webhooks", "sources")
    op.drop_index("idx_webhook_deliveries_created", table_name="webhook_deliveries")
    op.drop_index("idx_webhook_deliveries_open", table_name="webhook_deliveries")
    for col in ("source", "next_attempt_at", "attempts", "state"):
        op.drop_column("webhook_deliveries", col)
