"""Run on a list: rows whose answer came back empty ("Nothing found"), and
rows left out because they were empty.

batch_run_items.empty — the row's run succeeded with nothing in its answer
(every field blank, or no text); batch_runs.empty_count — how many;
batch_runs.skipped_count — rows with nothing in the template's columns,
kept as status "skipped" and never run.

Revision ID: bq1e2m3p4t5
Revises: gx1s2o3l4a5
Create Date: 2026-11-24
"""
import sqlalchemy as sa
from alembic import op

revision = "bq1e2m3p4t5"
down_revision = "gx1s2o3l4a5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("batch_run_items", sa.Column("empty", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("batch_runs", sa.Column("empty_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("batch_runs", sa.Column("skipped_count", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("batch_runs", "skipped_count")
    op.drop_column("batch_runs", "empty_count")
    op.drop_column("batch_run_items", "empty")
