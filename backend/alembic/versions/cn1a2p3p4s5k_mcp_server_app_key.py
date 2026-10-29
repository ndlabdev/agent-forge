"""An MCP server connected from the Apps page (docs/CONNECTIONS_PLAN.md CN1).

mcp_servers.app_key: its key in tools/mcp/directory.yaml — the Apps page
finds a space's connection to an app by it. None for a server added by URL.

Revision ID: cn1a2p3p4s5k
Revises: st1t2z3o4n5e
Create Date: 2026-10-29

"""
import sqlalchemy as sa
from alembic import op

revision = "cn1a2p3p4s5k"
down_revision = "st1t2z3o4n5e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("mcp_servers", sa.Column("app_key", sa.String(40), nullable=True))
    op.create_index("idx_mcp_servers_app", "mcp_servers", ["app_key", "user_id", "org_id"],
                    postgresql_where=sa.text("is_active = true AND app_key IS NOT NULL"), if_not_exists=True)


def downgrade() -> None:
    op.drop_index("idx_mcp_servers_app", table_name="mcp_servers", if_exists=True)
    op.drop_column("mcp_servers", "app_key")
