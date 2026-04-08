"""create batch_runs and batch_run_items tables

Revision ID: b1a2t3c4h5r6
Revises: w1d2g3t4e5m6
Create Date: 2026-04-08
"""

from alembic import op
import sqlalchemy as sa


revision = "b1a2t3c4h5r6"
down_revision = "w1d2g3t4e5m6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "batch_runs",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("agent_id", sa.String(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(20), server_default="pending", nullable=False),
        sa.Column("total_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("completed_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("failed_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("cancelled_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("concurrency", sa.Integer(), server_default="5", nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.TIMESTAMP(timezone=True), nullable=True),
    )

    op.create_index("idx_batch_runs_agent_user", "batch_runs", ["agent_id", "user_id"])
    op.create_index("idx_batch_runs_user_created", "batch_runs", ["user_id", "created_at"])

    op.create_table(
        "batch_run_items",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("batch_id", sa.String(), sa.ForeignKey("batch_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("run_id", sa.String(), sa.ForeignKey("runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("task", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), server_default="pending", nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_index("idx_batch_items_batch", "batch_run_items", ["batch_id"])
    op.create_index("idx_batch_items_batch_position", "batch_run_items", ["batch_id", "position"])
    op.create_index(
        "idx_batch_items_run", "batch_run_items", ["run_id"],
        postgresql_where="run_id IS NOT NULL",
    )


def downgrade() -> None:
    op.drop_index("idx_batch_items_run", table_name="batch_run_items")
    op.drop_index("idx_batch_items_batch_position", table_name="batch_run_items")
    op.drop_index("idx_batch_items_batch", table_name="batch_run_items")
    op.drop_table("batch_run_items")
    op.drop_index("idx_batch_runs_user_created", table_name="batch_runs")
    op.drop_index("idx_batch_runs_agent_user", table_name="batch_runs")
    op.drop_table("batch_runs")
