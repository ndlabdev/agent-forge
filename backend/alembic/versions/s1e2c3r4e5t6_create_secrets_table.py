"""create secrets table

Revision ID: s1e2c3r4e5t6
Revises: f4a8b1c9d3e7
Create Date: 2026-04-07
"""

from alembic import op
import sqlalchemy as sa


revision = "s1e2c3r4e5t6"
down_revision = "f4a8b1c9d3e7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "secrets",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.String(500), nullable=True),
        sa.Column("encrypted_value", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("last_used_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    # Partial unique indexes to handle NULL org_id correctly
    # (PostgreSQL treats NULL != NULL, so a plain UniqueConstraint won't work)
    op.create_index(
        "idx_secrets_user_name_personal", "secrets", ["user_id", "name"],
        unique=True, postgresql_where="org_id IS NULL",
    )
    op.create_index(
        "idx_secrets_org_name", "secrets", ["org_id", "name"],
        unique=True, postgresql_where="org_id IS NOT NULL",
    )


def downgrade() -> None:
    op.drop_index("idx_secrets_org_name", table_name="secrets")
    op.drop_index("idx_secrets_user_name_personal", table_name="secrets")
    op.drop_table("secrets")
