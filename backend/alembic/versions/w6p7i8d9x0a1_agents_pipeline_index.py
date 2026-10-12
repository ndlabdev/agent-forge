"""Agents with steps: find them without scanning the table.

- idx_agents_pipeline — the few agents that have steps (the stale-run sweep
  asks for them every minute)

Revision ID: w6p7i8d9x0a1
Revises: w5p6i7p8e9l0
Create Date: 2026-10-12
"""
from alembic import op
import sqlalchemy as sa


revision = "w6p7i8d9x0a1"
down_revision = "w5p6i7p8e9l0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "idx_agents_pipeline", "agents", ["id"],
        postgresql_where=sa.text("pipeline IS NOT NULL"), if_not_exists=True,
    )


def downgrade() -> None:
    op.drop_index("idx_agents_pipeline", table_name="agents", if_exists=True)
