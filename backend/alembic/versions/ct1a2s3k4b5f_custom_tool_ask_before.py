"""Custom tools: ask before running (docs/CUSTOM_TOOLS_PLAN.md CT1, Q2).

A tool that changes or deletes something (POST, PUT, PATCH, DELETE) makes
the agents it is added to ask first; a GET doesn't. Its managers can change
that per tool. Existing tools get the same rule by their method; agents that
already have them are left as they are.

Revision ID: ct1a2s3k4b5f
Revises: ct0n1a2m3e4s
Create Date: 2026-10-24

"""
import sqlalchemy as sa
from alembic import op

revision = "ct1a2s3k4b5f"
down_revision = "ct0n1a2m3e4s"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("custom_tools", sa.Column("ask_before", sa.Boolean(), nullable=False, server_default="true"))
    op.execute("UPDATE custom_tools SET ask_before = (http_method <> 'GET')")


def downgrade() -> None:
    op.drop_column("custom_tools", "ask_before")
