"""add approval_requests table and agent.approval_config column

Revision ID: a1p2r3v4l5s6
Revises: b1a2t3c4h5r6
Create Date: 2026-04-08
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "a1p2r3v4l5s6"
down_revision = "b1a2t3c4h5r6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add approval_config to agents
    op.add_column("agents", sa.Column("approval_config", postgresql.JSONB(), nullable=True))

    # Create approval_requests table
    op.create_table(
        "approval_requests",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("run_id", sa.String(), sa.ForeignKey("runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agent_id", sa.String(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("step", sa.Integer(), nullable=False),
        sa.Column("tool_name", sa.String(100), nullable=False),
        sa.Column("tool_input", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(20), server_default="pending", nullable=False),
        sa.Column("decided_by", sa.String(), nullable=True),
        sa.Column("decided_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("timeout_seconds", sa.Integer(), server_default="300", nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_index("idx_approvals_run", "approval_requests", ["run_id"])
    op.create_index(
        "idx_approvals_user_pending", "approval_requests", ["user_id", "status"],
        postgresql_where="status = 'pending'",
    )


def downgrade() -> None:
    op.drop_index("idx_approvals_user_pending", table_name="approval_requests")
    op.drop_index("idx_approvals_run", table_name="approval_requests")
    op.drop_table("approval_requests")
    op.drop_column("agents", "approval_config")
