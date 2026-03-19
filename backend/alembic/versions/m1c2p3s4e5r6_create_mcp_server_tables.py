"""create mcp server tables

Revision ID: m1c2p3s4e5r6
Revises: x1y2z3w4v5u6
Create Date: 2026-03-19
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "m1c2p3s4e5r6"
down_revision = "x1y2z3w4v5u6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mcp_servers",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("transport", sa.String(20), nullable=False, server_default="sse"),
        sa.Column("auth_type", sa.String(20), nullable=True),
        sa.Column("auth_config_encrypted", sa.Text(), nullable=True),
        sa.Column("headers", JSONB(), nullable=False, server_default="{}"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("last_discovered_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "name", name="uq_mcp_servers_user_name"),
    )

    op.create_index(
        "idx_mcp_servers_user_active", "mcp_servers", ["user_id", "created_at"],
        postgresql_where=sa.text("is_active = true"),
        if_not_exists=True,
    )
    op.create_index(
        "idx_mcp_servers_org_active", "mcp_servers", ["org_id", "created_at"],
        postgresql_where=sa.text("is_active = true AND org_id IS NOT NULL"),
        if_not_exists=True,
    )

    op.create_table(
        "mcp_server_tools",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("server_id", sa.String(), sa.ForeignKey("mcp_servers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("input_schema", JSONB(), nullable=False, server_default="{}"),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("server_id", "name", name="uq_mcp_server_tools_server_name"),
    )

    op.create_index(
        "idx_mcp_server_tools_server_id", "mcp_server_tools", ["server_id"],
        if_not_exists=True,
    )
    op.create_index(
        "idx_mcp_server_tools_server_enabled", "mcp_server_tools", ["server_id"],
        postgresql_where=sa.text("is_enabled = true"),
        if_not_exists=True,
    )


def downgrade() -> None:
    op.drop_table("mcp_server_tools")
    op.drop_table("mcp_servers")
