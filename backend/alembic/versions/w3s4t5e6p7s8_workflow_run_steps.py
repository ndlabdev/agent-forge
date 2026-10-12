"""Workflow runs: the steps a run started with.

- workflow_runs.steps — the workflow's steps when the run started: a run that
  is resumed later (after a crash, or an approval) must not change shape
  because the workflow was edited meanwhile

Revision ID: w3s4t5e6p7s8
Revises: w2a3p4p5r6o7
Create Date: 2026-10-11
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "w3s4t5e6p7s8"
down_revision = "w2a3p4p5r6o7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("workflow_runs", sa.Column("steps", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("workflow_runs", "steps")
