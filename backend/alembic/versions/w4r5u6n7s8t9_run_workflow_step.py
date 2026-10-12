"""Runs: the workflow step a run belongs to.

- runs.workflow_step — the step number of the workflow run it was made for
  (the run page groups a step's runs under it)

Revision ID: w4r5u6n7s8t9
Revises: w3s4t5e6p7s8
Create Date: 2026-10-11
"""
from alembic import op
import sqlalchemy as sa


revision = "w4r5u6n7s8t9"
down_revision = "w3s4t5e6p7s8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("workflow_step", sa.SmallInteger(), nullable=True))


def downgrade() -> None:
    op.drop_column("runs", "workflow_step")
