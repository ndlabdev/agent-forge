"""sprint 1 index tuning

Adds missing indexes and removes poor-selectivity / redundant ones identified
in docs/PRODUCTION_AUDIT.md:

* DB-9 — approval_requests needs an `agent_id` index for agent-detail listing
* DB-10 — credit_transactions queries always join (org_id, created_at DESC)
* DB-11 — `idx_runs_model_used` was single-column and rarely used alone
* DB-14 — `idx_usage_alerts_user` duplicates the existing unique constraint
* DB-15 — agents.tools JSONB column needs GIN for contains() queries

Revision ID: i1n2d3x4s5p6
Revises: p1l2t3w4h5s6
Create Date: 2026-05-11
"""

from alembic import op


revision = "i1n2d3x4s5p6"
down_revision = "p1l2t3w4h5s6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # DB-9: agent_id lookups
    op.create_index(
        "idx_approvals_agent", "approval_requests", ["agent_id"],
    )

    # DB-10: credit transactions composite for time-ordered org queries
    op.create_index(
        "idx_credit_txn_org_created", "credit_transactions",
        ["org_id", "created_at"],
        postgresql_where="org_id IS NOT NULL",
    )

    # DB-11: drop poor-selectivity single-column index — composite
    # (user_id, created_at) already exists and covers model_used as filter
    op.drop_index("idx_runs_model_used", table_name="runs")

    # DB-14: drop redundant — unique constraint on user_id already creates an index
    op.drop_index("idx_usage_alerts_user", table_name="usage_alerts")

    # DB-15: GIN for JSONB contains() queries on Agent.tools
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_agents_tools_gin "
        "ON agents USING gin (tools)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_agents_tools_gin")
    op.create_index("idx_usage_alerts_user", "usage_alerts", ["user_id"])
    op.create_index("idx_runs_model_used", "runs", ["model_used"])
    op.drop_index("idx_credit_txn_org_created", table_name="credit_transactions")
    op.drop_index("idx_approvals_agent", table_name="approval_requests")
