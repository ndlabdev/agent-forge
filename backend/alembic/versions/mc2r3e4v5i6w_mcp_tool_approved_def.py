"""MCP tools: keep the approved definition, to show what changed (docs/MCP_SERVERS_PLAN.md MC2).

A changed tool is reviewed against what was approved: its description,
parameters and annotations then and now. Tools whose definition is still the
approved one get it copied from their current columns; the others (changed
before this) show "the approved version wasn't kept".

Revision ID: mc2r3e4v5i6w
Revises: mc1t2r3u4s5t
Create Date: 2026-10-23

"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "mc2r3e4v5i6w"
down_revision = "mc1t2r3u4s5t"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("mcp_server_tools", sa.Column("approved_def", JSONB(), nullable=True))
    op.execute("""
        UPDATE mcp_server_tools SET approved_def = jsonb_build_object(
            'name', name, 'title', title, 'description', coalesce(description, ''),
            'input_schema', input_schema, 'output_schema', output_schema, 'annotations', annotations)
        WHERE approved_hash IS NOT NULL AND approved_hash = current_hash
    """)


def downgrade() -> None:
    op.drop_column("mcp_server_tools", "approved_def")
