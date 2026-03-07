"""add oauth fields to users

Revision ID: o7p1q5r8s9t0
Revises: n6o0p4q7r8s9
Create Date: 2026-03-07

"""
from alembic import op
import sqlalchemy as sa

revision = "o7p1q5r8s9t0"
down_revision = "n6o0p4q7r8s9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("users", "password_hash", existing_type=sa.String(255), nullable=True)
    op.add_column("users", sa.Column("oauth_provider", sa.String(20), nullable=True))
    op.add_column("users", sa.Column("oauth_provider_id", sa.String(255), nullable=True))
    op.add_column("users", sa.Column("avatar_url", sa.String(500), nullable=True))
    op.create_index(
        "ix_users_oauth_provider",
        "users",
        ["oauth_provider", "oauth_provider_id"],
        unique=True,
        postgresql_where=sa.text("oauth_provider IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_users_oauth_provider", table_name="users")
    op.drop_column("users", "avatar_url")
    op.drop_column("users", "oauth_provider_id")
    op.drop_column("users", "oauth_provider")
    op.alter_column("users", "password_hash", existing_type=sa.String(255), nullable=False)
