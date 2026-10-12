"""Workflow runs: the executor a run started with.

- workflow_runs.engine — "legacy" | "langgraph" (workers/workflow_runner.py)

Revision ID: w1f2l3o4w5e6
Revises: t1r2u3s4t5l6
Create Date: 2026-10-11
"""
from alembic import op
import sqlalchemy as sa


revision = "w1f2l3o4w5e6"
down_revision = "t1r2u3s4t5l6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("workflow_runs", sa.Column("engine", sa.String(20), nullable=False, server_default="legacy"))


def downgrade() -> None:
    op.drop_column("workflow_runs", "engine")
