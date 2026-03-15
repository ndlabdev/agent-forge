"""Optimize workflow indexes and add CHECK constraints.

- Replace idx_workflows_user_active with idx_workflows_user_active_created
  (composite partial index covering both WHERE and ORDER BY)
- Add CHECK constraint on workflows.total_runs >= 0
- Add CHECK constraint on workflow_runs.status valid values
- Add CHECK constraint on workflow_runs.total_credits_used >= 0

Revision ID: f7g8h9i0j1k2
Revises: e6f7g8h9i0j1
Create Date: 2026-03-15
"""

from alembic import op

revision = "f7g8h9i0j1k2"
down_revision = "e6f7g8h9i0j1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add composite partial index covering both WHERE and ORDER BY
    op.create_index(
        "idx_workflows_user_active_created",
        "workflows",
        ["user_id", "created_at"],
        postgresql_where="is_active = true",
    )

    # GIN index for JSONB containment queries (agent_id lookup in steps)
    op.create_index(
        "idx_workflows_steps_gin",
        "workflows",
        ["steps"],
        postgresql_using="gin",
        postgresql_ops={"steps": "jsonb_path_ops"},
    )

    # CHECK constraints
    op.create_check_constraint(
        "ck_workflows_total_runs_non_neg",
        "workflows",
        "total_runs >= 0",
    )
    op.create_check_constraint(
        "ck_workflow_runs_status_valid",
        "workflow_runs",
        "status IN ('pending', 'running', 'success', 'error', 'timeout')",
    )
    op.create_check_constraint(
        "ck_workflow_runs_credits_non_neg",
        "workflow_runs",
        "total_credits_used >= 0",
    )


def downgrade() -> None:
    op.drop_constraint("ck_workflow_runs_credits_non_neg", "workflow_runs", type_="check")
    op.drop_constraint("ck_workflow_runs_status_valid", "workflow_runs", type_="check")
    op.drop_constraint("ck_workflows_total_runs_non_neg", "workflows", type_="check")

    op.drop_index("idx_workflows_steps_gin", table_name="workflows")
    op.drop_index("idx_workflows_user_active_created", table_name="workflows")
