"""Add missing indexes from backend audit.

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-03-13

"""
from alembic import op

revision: str = "c3d4e5f6a7b8"
down_revision: str = "b2c3d4e5f6a7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Fix credit_transactions index: replace broken single-column index
    # with proper composite (user_id, created_at) for ORDER BY queries
    op.drop_index("idx_credit_transactions_user", table_name="credit_transactions")
    op.create_index(
        "idx_credit_transactions_user_created",
        "credit_transactions",
        ["user_id", "created_at"],
        postgresql_concurrently=True,
    )

    # Add model_used index for runs filter queries
    op.create_index(
        "idx_runs_model_used",
        "runs",
        ["model_used"],
        postgresql_concurrently=True,
    )

    # Add model_preference index for agent filter queries
    op.create_index(
        "idx_agents_model_preference",
        "agents",
        ["model_preference"],
        postgresql_concurrently=True,
    )

    # Replace single agent_id webhook index with composite (agent_id, user_id)
    op.drop_index("idx_webhooks_agent_id", table_name="agent_webhooks")
    op.create_index(
        "idx_webhooks_agent_user",
        "agent_webhooks",
        ["agent_id", "user_id"],
        postgresql_concurrently=True,
    )

    # Replace single workflow_id index with composite (workflow_id, created_at)
    op.drop_index("idx_workflow_runs_workflow", table_name="workflow_runs")
    op.create_index(
        "idx_workflow_runs_workflow_created",
        "workflow_runs",
        ["workflow_id", "created_at"],
        postgresql_concurrently=True,
    )


def downgrade() -> None:
    op.drop_index("idx_workflow_runs_workflow_created", table_name="workflow_runs")
    op.create_index("idx_workflow_runs_workflow", "workflow_runs", ["workflow_id"])

    op.drop_index("idx_webhooks_agent_user", table_name="agent_webhooks")
    op.create_index("idx_webhooks_agent_id", "agent_webhooks", ["agent_id"])

    op.drop_index("idx_agents_model_preference", table_name="agents")

    op.drop_index("idx_runs_model_used", table_name="runs")

    op.drop_index("idx_credit_transactions_user_created", table_name="credit_transactions")
    op.create_index("idx_credit_transactions_user", "credit_transactions", ["user_id"])
