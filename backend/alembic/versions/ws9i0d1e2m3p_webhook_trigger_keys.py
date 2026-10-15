"""Idempotency keys of webhook triggers live in the database (they were in
the cache Redis, which may evict or lose them).

Revision ID: ws9i0d1e2m3p
Revises: wr8r9e0t1u2r
Create Date: 2026-10-15

"""
import sqlalchemy as sa
from alembic import op

revision = "ws9i0d1e2m3p"
down_revision = "wr8r9e0t1u2r"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "webhook_trigger_keys",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("webhook_id", sa.String(), sa.ForeignKey("agent_webhooks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("key_hash", sa.String(64), nullable=False),
        sa.Column("run_id", sa.String(), sa.ForeignKey("runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("idx_webhook_trigger_keys_key", "webhook_trigger_keys", ["webhook_id", "key_hash"], unique=True)
    op.create_index("idx_webhook_trigger_keys_created", "webhook_trigger_keys", ["created_at"])


def downgrade() -> None:
    op.drop_table("webhook_trigger_keys")
