"""Remove fine-tuning (replaced by RAG + Learned Examples).

Fine-tuning never took effect ("Apply Model" set an `ft:` model id that the
router ignores because it is not in ai_models) and OpenAI is winding down its
fine-tuning platform. See docs/RAG_REPLACES_FINE_TUNING_PLAN.md.

Drops fine_tune_jobs, fine_tune_dataset_runs and fine_tune_datasets. runs.rating
(added by the fine-tuning migration) stays — run ratings are their own feature.

Irreversible for data: downgrade recreates the tables EMPTY.

Revision ID: d1r2o3p4f5t6
Revises: v1e2c3t4o5r6
Create Date: 2026-10-02
"""
from alembic import op
import sqlalchemy as sa


revision = "d1r2o3p4f5t6"
down_revision = "v1e2c3t4o5r6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # An agent pointed at a fine-tuned model id was silently routed to 'auto'
    # anyway; make that explicit.
    op.execute("UPDATE agents SET model_preference = 'auto' WHERE model_preference LIKE 'ft:%'")
    op.drop_table("fine_tune_jobs")
    op.drop_table("fine_tune_dataset_runs")
    op.drop_table("fine_tune_datasets")


def downgrade() -> None:
    op.create_table(
        "fine_tune_datasets",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("agent_id", sa.String(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("run_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("idx_ft_datasets_agent_user", "fine_tune_datasets", ["agent_id", "user_id", "created_at"])
    op.create_index("idx_ft_datasets_user", "fine_tune_datasets", ["user_id"])
    op.create_table(
        "fine_tune_dataset_runs",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("dataset_id", sa.String(), sa.ForeignKey("fine_tune_datasets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("run_id", sa.String(), sa.ForeignKey("runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("dataset_id", "run_id", name="uq_ft_dataset_run"),
    )
    op.create_index("idx_ft_dataset_runs_dataset", "fine_tune_dataset_runs", ["dataset_id", "created_at"])
    op.create_index("idx_ft_dataset_runs_run", "fine_tune_dataset_runs", ["run_id"])
    op.create_table(
        "fine_tune_jobs",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("agent_id", sa.String(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("dataset_id", sa.String(), sa.ForeignKey("fine_tune_datasets.id", ondelete="SET NULL"), nullable=True),
        sa.Column("openai_job_id", sa.String(200), nullable=True),
        sa.Column("openai_model_id", sa.String(200), nullable=True),
        sa.Column("base_model", sa.String(50), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="pending"),
        sa.Column("training_file_id", sa.String(200), nullable=True),
        sa.Column("trained_tokens", sa.Integer(), nullable=True),
        sa.Column("epochs", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("run_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("completed_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("idx_ft_jobs_agent_user", "fine_tune_jobs", ["agent_id", "user_id", "created_at"])
    op.create_index("idx_ft_jobs_user", "fine_tune_jobs", ["user_id"])
    op.create_index("idx_ft_jobs_dataset", "fine_tune_jobs", ["dataset_id"])
    op.create_index(
        "idx_ft_jobs_active", "fine_tune_jobs", ["agent_id", "status"],
        postgresql_where=sa.text("status IN ('pending', 'validating', 'running')"),
    )
