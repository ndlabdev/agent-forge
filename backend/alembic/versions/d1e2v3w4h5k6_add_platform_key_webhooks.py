"""add platform key webhooks

Revision ID: d1e2v3w4h5k6
Revises: u1s2a3g4e5s6
Create Date: 2026-03-22
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision = "d1e2v3w4h5k6"
down_revision = "u1s2a3g4e5s6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "platform_key_webhooks",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("api_key_id", sa.String(), sa.ForeignKey("platform_api_keys.id", ondelete="CASCADE"), nullable=False),
        sa.Column("url", sa.String(500), nullable=False),
        sa.Column("events", JSONB, nullable=False),
        sa.Column("secret", sa.String(64), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("idx_pk_webhooks_api_key", "platform_key_webhooks", ["api_key_id"])
    op.create_index(
        "idx_pk_webhooks_key_active",
        "platform_key_webhooks",
        ["api_key_id"],
        postgresql_where="is_active = true",
    )
    op.create_index("idx_pk_webhooks_user", "platform_key_webhooks", ["user_id"])


def downgrade() -> None:
    op.drop_index("idx_pk_webhooks_user", "platform_key_webhooks")
    op.drop_index("idx_pk_webhooks_key_active", "platform_key_webhooks")
    op.drop_index("idx_pk_webhooks_api_key", "platform_key_webhooks")
    op.drop_table("platform_key_webhooks")
