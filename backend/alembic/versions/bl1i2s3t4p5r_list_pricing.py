"""Run on a list is charged by its model use (core/run_billing.py).

batch_runs.due_credits — what its rows come to so far, fractions and all;
batch_runs.charged_credits — what was taken for them (the next whole credit).

Revision ID: bl1i2s3t4p5r
Revises: bq1e2m3p4t5
Create Date: 2026-11-24
"""
import sqlalchemy as sa
from alembic import op

revision = "bl1i2s3t4p5r"
down_revision = "bq1e2m3p4t5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("batch_runs", sa.Column("due_credits", sa.Numeric(14, 4), nullable=False, server_default="0"))
    op.add_column("batch_runs", sa.Column("charged_credits", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("batch_runs", "charged_credits")
    op.drop_column("batch_runs", "due_credits")
