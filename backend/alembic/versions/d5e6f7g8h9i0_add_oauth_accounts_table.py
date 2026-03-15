"""Add oauth_accounts table for multi-provider OAuth support

Revision ID: d5e6f7g8h9i0
Revises: b8c3d9e4f5a6
Create Date: 2026-03-15

"""
from alembic import op
import sqlalchemy as sa

revision: str = "d5e6f7g8h9i0"
down_revision: str = "b8c3d9e4f5a6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "oauth_accounts",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("provider_id", sa.String(255), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_oauth_accounts_user_id", "oauth_accounts", ["user_id"])
    op.create_unique_constraint("uq_oauth_provider_id", "oauth_accounts", ["provider", "provider_id"])

    # Migrate existing OAuth data from users table
    conn = op.get_bind()
    conn.execute(
        sa.text(
            "INSERT INTO oauth_accounts (id, user_id, provider, provider_id) "
            "SELECT gen_random_uuid()::text, id, oauth_provider, oauth_provider_id "
            "FROM users WHERE oauth_provider IS NOT NULL AND oauth_provider_id IS NOT NULL"
        )
    )


def downgrade() -> None:
    op.drop_table("oauth_accounts")
