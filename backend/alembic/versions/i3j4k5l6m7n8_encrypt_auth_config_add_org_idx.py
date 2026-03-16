"""Encrypt auth_config column and add org_id index

Revision ID: i3j4k5l6m7n8
Revises: h2i3j4k5l6m7
Create Date: 2026-03-17

"""

from alembic import op
import sqlalchemy as sa

revision: str = "i3j4k5l6m7n8"
down_revision: str = "h2i3j4k5l6m7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Rename auth_config (JSONB) to auth_config_encrypted (TEXT) for AES-256-GCM storage
    op.alter_column("custom_tools", "auth_config", new_column_name="auth_config_encrypted")
    op.alter_column(
        "custom_tools", "auth_config_encrypted",
        type_=sa.Text(), existing_type=sa.dialects.postgresql.JSONB(),
        existing_nullable=True,
    )

    # Add index on org_id for org-based visibility queries
    op.create_index(
        "idx_custom_tools_org_id", "custom_tools", ["org_id"],
        postgresql_where="org_id IS NOT NULL",
    )


def downgrade() -> None:
    op.drop_index("idx_custom_tools_org_id", table_name="custom_tools")
    op.alter_column(
        "custom_tools", "auth_config_encrypted",
        type_=sa.dialects.postgresql.JSONB(), existing_type=sa.Text(),
        existing_nullable=True,
    )
    op.alter_column("custom_tools", "auth_config_encrypted", new_column_name="auth_config")
