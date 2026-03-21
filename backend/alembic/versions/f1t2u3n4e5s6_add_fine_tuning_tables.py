"""add fine tuning tables

Revision ID: f1t2u3n4e5s6
Revises: a1l2e3r4t5s6
Create Date: 2026-03-20
"""
from alembic import op
import sqlalchemy as sa

revision = "f1t2u3n4e5s6"
down_revision = "a1l2e3r4t5s6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add rating column to runs
    op.add_column("runs", sa.Column("rating", sa.SmallInteger(), nullable=True))
    op.create_index(
        "idx_runs_agent_rated", "runs",
        ["agent_id", "user_id", "created_at"],
        postgresql_where="rating IS NOT NULL",
        if_not_exists=True,
    )

    # Fine-tune datasets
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
    op.create_index("idx_ft_datasets_agent_user", "fine_tune_datasets", ["agent_id", "user_id", "created_at"], if_not_exists=True)
    op.create_index("idx_ft_datasets_user", "fine_tune_datasets", ["user_id"], if_not_exists=True)

    # Fine-tune dataset runs (join table)
    op.create_table(
        "fine_tune_dataset_runs",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("dataset_id", sa.String(), sa.ForeignKey("fine_tune_datasets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("run_id", sa.String(), sa.ForeignKey("runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("dataset_id", "run_id", name="uq_ft_dataset_run"),
    )
    op.create_index("idx_ft_dataset_runs_dataset", "fine_tune_dataset_runs", ["dataset_id", "created_at"], if_not_exists=True)
    op.create_index("idx_ft_dataset_runs_run", "fine_tune_dataset_runs", ["run_id"], if_not_exists=True)

    # Fine-tune jobs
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
    op.create_index("idx_ft_jobs_agent_user", "fine_tune_jobs", ["agent_id", "user_id", "created_at"], if_not_exists=True)
    op.create_index("idx_ft_jobs_user", "fine_tune_jobs", ["user_id"], if_not_exists=True)
    op.create_index("idx_ft_jobs_dataset", "fine_tune_jobs", ["dataset_id"], if_not_exists=True)
    op.create_index(
        "idx_ft_jobs_active", "fine_tune_jobs",
        ["agent_id", "status"],
        postgresql_where="status IN ('pending', 'validating', 'running')",
        if_not_exists=True,
    )


def downgrade() -> None:
    op.drop_index("idx_ft_jobs_active", table_name="fine_tune_jobs")
    op.drop_index("idx_ft_jobs_dataset", table_name="fine_tune_jobs")
    op.drop_index("idx_ft_jobs_user", table_name="fine_tune_jobs")
    op.drop_index("idx_ft_jobs_agent_user", table_name="fine_tune_jobs")
    op.drop_table("fine_tune_jobs")
    op.drop_index("idx_ft_dataset_runs_run", table_name="fine_tune_dataset_runs")
    op.drop_index("idx_ft_dataset_runs_dataset", table_name="fine_tune_dataset_runs")
    op.drop_table("fine_tune_dataset_runs")
    op.drop_index("idx_ft_datasets_user", table_name="fine_tune_datasets")
    op.drop_index("idx_ft_datasets_agent_user", table_name="fine_tune_datasets")
    op.drop_table("fine_tune_datasets")
    op.drop_index("idx_runs_agent_rated", table_name="runs")
    op.drop_column("runs", "rating")
