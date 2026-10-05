"""MCP / A2A interop: agents.interop, platform_api_keys.agent_ids, runs.origin,
chat_sessions.origin. Nullable ADD COLUMNs: metadata-only.

Revision ID: i1n2t3e4r5o6
Revises: a0p1t2i3m4z5
Create Date: 2026-10-05
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "i1n2t3e4r5o6"
down_revision = "a0p1t2i3m4z5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agents", sa.Column("interop", postgresql.JSONB(), nullable=True))
    op.add_column("platform_api_keys", sa.Column("agent_ids", postgresql.JSONB(), nullable=True))
    op.add_column("runs", sa.Column("origin", sa.String(20), nullable=True))
    op.add_column("chat_sessions", sa.Column("origin", sa.String(20), nullable=True))


def downgrade() -> None:
    op.drop_column("chat_sessions", "origin")
    op.drop_column("runs", "origin")
    op.drop_column("platform_api_keys", "agent_ids")
    op.drop_column("agents", "interop")
