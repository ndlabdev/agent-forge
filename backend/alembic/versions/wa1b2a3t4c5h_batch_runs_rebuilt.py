"""Batch runs: what the dispatcher and the template mode need.

- runs.batch_id: a run made for a batch (its finish updates the batch; it
  sends no notification of its own)
- batch_run_items.attempt (a retried item runs again under a new run),
  batch_run_items.data (the row a templated task was made from), and an index
  on (batch_id, status) for claiming items
- batch_runs.stop_reason (why a batch stopped before its end),
  batch_runs.task_template and batch_runs.columns (template mode)

All additive and nullable (or with a server default).

Revision ID: wa1b2a3t4c5h
Revises: w9v0e1r2s3n4
Create Date: 2026-10-12
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision = "wa1b2a3t4c5h"
down_revision = "w9v0e1r2s3n4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("batch_id", sa.String(), nullable=True))
    op.create_foreign_key("fk_runs_batch", "runs", "batch_runs", ["batch_id"], ["id"], ondelete="SET NULL")
    op.create_index("idx_runs_batch", "runs", ["batch_id"], postgresql_where=sa.text("batch_id IS NOT NULL"),
                    if_not_exists=True)

    op.add_column("batch_run_items", sa.Column("attempt", sa.SmallInteger(), nullable=False, server_default="0"))
    op.add_column("batch_run_items", sa.Column("data", JSONB(), nullable=True))
    op.create_index("idx_batch_items_batch_status", "batch_run_items", ["batch_id", "status"], if_not_exists=True)

    op.add_column("batch_runs", sa.Column("stop_reason", sa.String(40), nullable=True))
    op.add_column("batch_runs", sa.Column("task_template", sa.Text(), nullable=True))
    op.add_column("batch_runs", sa.Column("columns", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("batch_runs", "columns")
    op.drop_column("batch_runs", "task_template")
    op.drop_column("batch_runs", "stop_reason")
    op.drop_index("idx_batch_items_batch_status", table_name="batch_run_items", if_exists=True)
    op.drop_column("batch_run_items", "data")
    op.drop_column("batch_run_items", "attempt")
    op.drop_index("idx_runs_batch", table_name="runs", if_exists=True)
    op.drop_constraint("fk_runs_batch", "runs", type_="foreignkey")
    op.drop_column("runs", "batch_id")
