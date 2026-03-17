"""add_platform_api_keys

Revision ID: p1l2a3t4f5o6
Revises: a5c6t7i8v9f0
Create Date: 2026-03-17
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "p1l2a3t4f5o6"
down_revision = "a5c6t7i8v9f0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "platform_api_keys",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("key_prefix", sa.String(16), nullable=False),
        sa.Column("hashed_key", sa.String(64), nullable=False),
        sa.Column("scopes", JSONB, nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("last_used_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("expires_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("idx_platform_api_keys_hash", "platform_api_keys", ["hashed_key"], unique=True)
    op.create_index(
        "idx_platform_api_keys_user_active",
        "platform_api_keys",
        ["user_id"],
        postgresql_where=sa.text("is_active = true"),
    )


def downgrade() -> None:
    op.drop_index("idx_platform_api_keys_user_active", table_name="platform_api_keys")
    op.drop_index("idx_platform_api_keys_hash", table_name="platform_api_keys")
    op.drop_table("platform_api_keys")
