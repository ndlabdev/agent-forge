"""Agents with steps: an agent can be a pipeline of steps, and a run can run one.

- agents.pipeline — the agent's steps (same shape as a workflow's). Set = a
  multi-step agent: running it runs the steps instead of the model loop.
- runs.pipeline — of a run of such an agent: the steps it started with, the
  step it is on, and the credits / cost of the runs its steps made.
- runs.pipeline_step — of a run made by a step: that step's number
  (its parent_run_id is the pipeline run).

Revision ID: w5p6i7p8e9l0
Revises: w4r5u6n7s8t9
Create Date: 2026-10-12
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "w5p6i7p8e9l0"
down_revision = "w4r5u6n7s8t9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agents", sa.Column("pipeline", postgresql.JSONB(), nullable=True))
    op.add_column("runs", sa.Column("pipeline", postgresql.JSONB(), nullable=True))
    op.add_column("runs", sa.Column("pipeline_step", sa.SmallInteger(), nullable=True))


def downgrade() -> None:
    op.drop_column("runs", "pipeline_step")
    op.drop_column("runs", "pipeline")
    op.drop_column("agents", "pipeline")
