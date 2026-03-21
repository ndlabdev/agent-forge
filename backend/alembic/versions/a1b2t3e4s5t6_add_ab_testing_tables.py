"""Add A/B testing tables

Revision ID: a1b2t3e4s5t6
Revises: f1t2u3n4e5s6
Create Date: 2026-03-21

"""
from alembic import op
import sqlalchemy as sa

revision = "a1b2t3e4s5t6"
down_revision = "f1t2u3n4e5s6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── ab_tests ─────────────────────────────────────────────
    op.create_table(
        "ab_tests",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("agent_id", sa.String(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), server_default="draft", nullable=False),
        sa.Column("variant_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("task_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("completed_runs", sa.Integer(), server_default="0", nullable=False),
        sa.Column("total_runs", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("completed_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("idx_ab_tests_agent_user", "ab_tests", ["agent_id", "user_id", "created_at"])
    op.create_index("idx_ab_tests_user", "ab_tests", ["user_id"])
    op.create_index(
        "idx_ab_tests_active", "ab_tests", ["agent_id", "status"],
        postgresql_where=sa.text("status IN ('draft', 'running')"),
    )

    # ── ab_test_variants ─────────────────────────────────────
    op.create_table(
        "ab_test_variants",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("test_id", sa.String(), sa.ForeignKey("ab_tests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("system_prompt", sa.Text(), nullable=True),
        sa.Column("model", sa.String(100), nullable=True),
        sa.Column("variant_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("avg_cost", sa.Float(), nullable=True),
        sa.Column("avg_tokens", sa.Float(), nullable=True),
        sa.Column("avg_duration_ms", sa.Float(), nullable=True),
        sa.Column("avg_output_length", sa.Float(), nullable=True),
        sa.Column("success_rate", sa.Float(), nullable=True),
        sa.Column("total_runs", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("idx_ab_variants_test", "ab_test_variants", ["test_id", "variant_order"])

    # ── ab_test_runs ─────────────────────────────────────────
    op.create_table(
        "ab_test_runs",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("test_id", sa.String(), sa.ForeignKey("ab_tests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("variant_id", sa.String(), sa.ForeignKey("ab_test_variants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("run_id", sa.String(), sa.ForeignKey("runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("task_index", sa.Integer(), nullable=False),
        sa.Column("task_text", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=True),
        sa.Column("total_cost", sa.Float(), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("output_length", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("idx_ab_test_runs_variant", "ab_test_runs", ["variant_id", "created_at"])
    op.create_index("idx_ab_test_runs_test", "ab_test_runs", ["test_id"])
    op.create_index("idx_ab_test_runs_run", "ab_test_runs", ["run_id"])


def downgrade() -> None:
    op.drop_table("ab_test_runs")
    op.drop_table("ab_test_variants")
    op.drop_table("ab_tests")
