"""Create custom_tools table for user-defined HTTP tools

Revision ID: g1h2i3j4k5l6
Revises: f7g8h9i0j1k2
Create Date: 2026-03-16

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "g1h2i3j4k5l6"
down_revision: str = "g2h3i4j5k6l7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "custom_tools",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("display_name", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("input_schema", JSONB, nullable=False, server_default="{}"),
        sa.Column("http_method", sa.String(10), nullable=False, server_default="GET"),
        sa.Column("url_template", sa.Text(), nullable=False),
        sa.Column("headers_template", JSONB, nullable=False, server_default="{}"),
        sa.Column("body_template", JSONB, nullable=True),
        sa.Column("query_params_template", JSONB, nullable=True),
        sa.Column("auth_type", sa.String(20), nullable=True),
        sa.Column("auth_config", JSONB, nullable=True),
        sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default="15"),
        sa.Column("is_active", sa.Boolean(), server_default="true"),
        sa.Column("test_payload", JSONB, nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    op.create_unique_constraint("uq_custom_tools_user_name", "custom_tools", ["user_id", "name"])
    op.create_index(
        "idx_custom_tools_user_active", "custom_tools", ["user_id"],
        postgresql_where=sa.text("is_active = true"),
    )


def downgrade() -> None:
    op.drop_table("custom_tools")
