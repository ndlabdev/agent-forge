"""MCP tools: trust — new tools start off, approved definitions are pinned (docs/MCP_SERVERS_PLAN.md MC1).

Tools discovered before this keep working: they are "approved", and their
first discovery afterwards pins what they are then (approved_hash NULL until
then). New tools start off ("new"); a definition that changes is held back
("changed") until someone reviews it.

Revision ID: mc1t2r3u4s5t
Revises: mc0h2a3n4d5l
Create Date: 2026-10-22

"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "mc1t2r3u4s5t"
down_revision = "mc0h2a3n4d5l"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("mcp_server_tools", sa.Column("title", sa.String(200), nullable=True))
    op.add_column("mcp_server_tools", sa.Column("output_schema", JSONB(), nullable=True))
    op.add_column("mcp_server_tools", sa.Column("annotations", JSONB(), nullable=True))
    op.add_column("mcp_server_tools", sa.Column("state", sa.String(12), nullable=False, server_default="new"))
    op.add_column("mcp_server_tools", sa.Column("current_hash", sa.CHAR(64), nullable=True))
    op.add_column("mcp_server_tools", sa.Column("approved_hash", sa.CHAR(64), nullable=True))
    op.add_column("mcp_server_tools", sa.Column("flags", JSONB(), nullable=False, server_default="[]"))
    op.add_column("mcp_server_tools", sa.Column("ask_before", sa.Boolean(), nullable=False, server_default="true"))
    op.execute("UPDATE mcp_server_tools SET state = 'approved'")
    op.alter_column("mcp_server_tools", "is_enabled", server_default="false")


def downgrade() -> None:
    op.alter_column("mcp_server_tools", "is_enabled", server_default="true")
    for col in ("ask_before", "flags", "approved_hash", "current_hash", "state", "annotations", "output_schema", "title"):
        op.drop_column("mcp_server_tools", col)
