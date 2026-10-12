"""Workflow approval steps: a workflow run can wait for a person.

- workflow_runs.status gains 'waiting_approval'
- approval_requests.workflow_run_id — the request belongs to a workflow run
  instead of an agent run (run_id / agent_id become optional; exactly one of
  run_id / workflow_run_id is set)

Revision ID: w2a3p4p5r6o7
Revises: w1f2l3o4w5e6
Create Date: 2026-10-11
"""
from alembic import op
import sqlalchemy as sa


revision = "w2a3p4p5r6o7"
down_revision = "w1f2l3o4w5e6"
branch_labels = None
depends_on = None

_STATUSES = "'pending', 'running', 'success', 'error', 'timeout'"


def upgrade() -> None:
    op.drop_constraint("ck_workflow_runs_status_valid", "workflow_runs", type_="check")
    op.create_check_constraint(
        "ck_workflow_runs_status_valid", "workflow_runs",
        f"status IN ({_STATUSES}, 'waiting_approval')",
    )
    op.drop_index("idx_workflow_runs_active", table_name="workflow_runs")
    op.create_index(
        "idx_workflow_runs_active", "workflow_runs", ["status"],
        postgresql_where=sa.text("status IN ('pending', 'running', 'waiting_approval')"),
    )

    op.add_column("approval_requests", sa.Column(
        "workflow_run_id", sa.String(), sa.ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=True))
    op.alter_column("approval_requests", "run_id", existing_type=sa.String(), nullable=True)
    op.alter_column("approval_requests", "agent_id", existing_type=sa.String(), nullable=True)
    op.create_index(
        "idx_approvals_workflow_run", "approval_requests", ["workflow_run_id"],
        postgresql_where=sa.text("workflow_run_id IS NOT NULL"),
    )
    op.create_check_constraint(
        "ck_approvals_one_target", "approval_requests", "(run_id IS NULL) <> (workflow_run_id IS NULL)")


def downgrade() -> None:
    op.execute("DELETE FROM approval_requests WHERE workflow_run_id IS NOT NULL")
    op.drop_constraint("ck_approvals_one_target", "approval_requests", type_="check")
    op.drop_index("idx_approvals_workflow_run", table_name="approval_requests")
    op.alter_column("approval_requests", "agent_id", existing_type=sa.String(), nullable=False)
    op.alter_column("approval_requests", "run_id", existing_type=sa.String(), nullable=False)
    op.drop_column("approval_requests", "workflow_run_id")

    op.execute("UPDATE workflow_runs SET status = 'error' WHERE status = 'waiting_approval'")
    op.drop_index("idx_workflow_runs_active", table_name="workflow_runs")
    op.create_index(
        "idx_workflow_runs_active", "workflow_runs", ["status"],
        postgresql_where=sa.text("status IN ('pending', 'running')"),
    )
    op.drop_constraint("ck_workflow_runs_status_valid", "workflow_runs", type_="check")
    op.create_check_constraint("ck_workflow_runs_status_valid", "workflow_runs", f"status IN ({_STATUSES})")
