"""runs.mode / runs.research — Deep Research runs.

mode: "standard" (agent loop) | "research" (Deep Research pipeline).
research: {"depth": "quick"|"standard"|"deep", "include_kb": bool}.
Metadata-only ALTERs (constant default / nullable).

Revision ID: d5r6e7s8e9a0
Revises: i8m9g0e1n2r3
Create Date: 2026-10-04
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "d5r6e7s8e9a0"
down_revision = "i8m9g0e1n2r3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("mode", sa.String(20), nullable=False, server_default="standard"))
    op.add_column("runs", sa.Column("research", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("runs", "research")
    op.drop_column("runs", "mode")
