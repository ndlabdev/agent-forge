"""Runs: the tools an agent has that its run couldn't use (docs/MCP_SERVERS_PLAN.md MC4).

An agent keeps a tool that stopped working (its MCP server deleted, the tool
dropped or held back): its runs go on without it, and say so — the names
are kept on the run, shown on its page. Nullable: no table rewrite.

Revision ID: mc4u5s6a7g8e
Revises: mc3o4a5u6t7h
Create Date: 2026-10-23

"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "mc4u5s6a7g8e"
down_revision = "mc3o4a5u6t7h"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("missing_tools", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("runs", "missing_tools")
