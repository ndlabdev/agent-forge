"""agent_optimizations (Auto-Optimize) · runs.feedback (why a run was rated).

runs.feedback: {"reason": wrong|incomplete|ignored_instructions|format|too_long|other,
"comment": str} — optional detail for a thumbs-down. Nullable ADD COLUMN:
metadata-only.

Revision ID: a0p1t2i3m4z5
Revises: t0o1l2r3s4h5
Create Date: 2026-10-04
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "a0p1t2i3m4z5"
down_revision = "t0o1l2r3s4h5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_optimizations",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("agent_id", sa.String(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="queued"),
        sa.Column("phase", sa.String(20), nullable=True),
        sa.Column("progress", postgresql.JSONB(), nullable=True),
        sa.Column("base_version", sa.Integer(), nullable=False),
        sa.Column("base_prompt", sa.Text(), nullable=False),
        sa.Column("cases", postgresql.JSONB(), nullable=True),
        sa.Column("baseline", postgresql.JSONB(), nullable=True),
        sa.Column("diagnosis", postgresql.JSONB(), nullable=True),
        sa.Column("candidates", postgresql.JSONB(), nullable=True),
        sa.Column("recommended", sa.Integer(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("agent_model", sa.String(100), nullable=True),
        sa.Column("judge_model", sa.String(100), nullable=True),
        sa.Column("optimizer_model", sa.String(100), nullable=True),
        sa.Column("credits_reserved", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("credits_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_cost", sa.Float(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("applied_version", sa.Integer(), nullable=True),
        sa.Column("applied_candidate", sa.Integer(), nullable=True),
        sa.Column("started_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("completed_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("idx_agent_optimizations_agent", "agent_optimizations", ["agent_id", "created_at"])
    op.create_index("idx_agent_optimizations_user", "agent_optimizations", ["user_id", "created_at"])
    op.add_column("runs", sa.Column("feedback", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("runs", "feedback")
    op.drop_index("idx_agent_optimizations_user", table_name="agent_optimizations")
    op.drop_index("idx_agent_optimizations_agent", table_name="agent_optimizations")
    op.drop_table("agent_optimizations")
