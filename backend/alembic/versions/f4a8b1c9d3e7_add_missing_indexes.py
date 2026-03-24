"""add missing trigram and FK indexes

Revision ID: f4a8b1c9d3e7
Revises: d1e2v3w4h5k6
Create Date: 2026-03-24
"""

from alembic import op
import sqlalchemy as sa


revision = "f4a8b1c9d3e7"
down_revision = "d1e2v3w4h5k6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ------------------------------------------------------------------
    # 1. Enable pg_trgm extension (required for GIN trigram indexes)
    # ------------------------------------------------------------------
    op.execute(sa.text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))

    # ------------------------------------------------------------------
    # 2. GIN trigram indexes for ILIKE searches
    # ------------------------------------------------------------------
    # Agent name + description
    op.execute(
        sa.text(
            "CREATE INDEX IF NOT EXISTS idx_agents_name_trgm "
            "ON agents USING gin (name gin_trgm_ops)"
        )
    )
    op.execute(
        sa.text(
            "CREATE INDEX IF NOT EXISTS idx_agents_desc_trgm "
            "ON agents USING gin (description gin_trgm_ops)"
        )
    )

    # Run task text
    op.execute(
        sa.text(
            "CREATE INDEX IF NOT EXISTS idx_runs_task_trgm "
            "ON runs USING gin (task gin_trgm_ops)"
        )
    )

    # User email
    op.execute(
        sa.text(
            "CREATE INDEX IF NOT EXISTS idx_users_email_trgm "
            "ON users USING gin (email gin_trgm_ops)"
        )
    )

    # Knowledge base name + description
    op.execute(
        sa.text(
            "CREATE INDEX IF NOT EXISTS idx_kb_name_trgm "
            "ON knowledge_bases USING gin (name gin_trgm_ops)"
        )
    )
    op.execute(
        sa.text(
            "CREATE INDEX IF NOT EXISTS idx_kb_desc_trgm "
            "ON knowledge_bases USING gin (description gin_trgm_ops)"
        )
    )

    # Custom tool name
    op.execute(
        sa.text(
            "CREATE INDEX IF NOT EXISTS idx_custom_tools_name_trgm "
            "ON custom_tools USING gin (name gin_trgm_ops)"
        )
    )

    # ------------------------------------------------------------------
    # 3. Missing foreign-key indexes
    # ------------------------------------------------------------------
    op.create_index(
        "idx_agents_user_id", "agents", ["user_id"], if_not_exists=True
    )
    op.create_index(
        "idx_runs_schedule_id", "runs", ["schedule_id"], if_not_exists=True
    )
    op.create_index(
        "idx_runs_workflow_run_id", "runs", ["workflow_run_id"], if_not_exists=True
    )
    op.create_index(
        "idx_notifications_agent_id",
        "notifications",
        ["agent_id"],
        if_not_exists=True,
    )
    op.create_index(
        "idx_notifications_run_id",
        "notifications",
        ["run_id"],
        if_not_exists=True,
    )
    op.create_index(
        "idx_custom_tools_user_id",
        "custom_tools",
        ["user_id"],
        if_not_exists=True,
    )
    op.create_index(
        "idx_custom_tools_org_id",
        "custom_tools",
        ["org_id"],
        if_not_exists=True,
    )
    op.create_index(
        "idx_org_invitations_invited_by",
        "org_invitations",
        ["invited_by"],
        if_not_exists=True,
    )
    op.create_index(
        "idx_credit_transactions_run_id",
        "credit_transactions",
        ["run_id"],
        if_not_exists=True,
    )
    op.create_index(
        "idx_agent_memories_run_id",
        "agent_memories",
        ["run_id"],
        if_not_exists=True,
    )


def downgrade() -> None:
    # ------------------------------------------------------------------
    # Drop FK indexes
    # ------------------------------------------------------------------
    op.drop_index("idx_agent_memories_run_id", table_name="agent_memories", if_exists=True)
    op.drop_index("idx_credit_transactions_run_id", table_name="credit_transactions", if_exists=True)
    op.drop_index("idx_org_invitations_invited_by", table_name="org_invitations", if_exists=True)
    op.drop_index("idx_custom_tools_org_id", table_name="custom_tools", if_exists=True)
    op.drop_index("idx_custom_tools_user_id", table_name="custom_tools", if_exists=True)
    op.drop_index("idx_notifications_run_id", table_name="notifications", if_exists=True)
    op.drop_index("idx_notifications_agent_id", table_name="notifications", if_exists=True)
    op.drop_index("idx_runs_workflow_run_id", table_name="runs", if_exists=True)
    op.drop_index("idx_runs_schedule_id", table_name="runs", if_exists=True)
    op.drop_index("idx_agents_user_id", table_name="agents", if_exists=True)

    # ------------------------------------------------------------------
    # Drop GIN trigram indexes
    # ------------------------------------------------------------------
    op.execute(sa.text("DROP INDEX IF EXISTS idx_custom_tools_name_trgm"))
    op.execute(sa.text("DROP INDEX IF EXISTS idx_kb_desc_trgm"))
    op.execute(sa.text("DROP INDEX IF EXISTS idx_kb_name_trgm"))
    op.execute(sa.text("DROP INDEX IF EXISTS idx_users_email_trgm"))
    op.execute(sa.text("DROP INDEX IF EXISTS idx_runs_task_trgm"))
    op.execute(sa.text("DROP INDEX IF EXISTS idx_agents_desc_trgm"))
    op.execute(sa.text("DROP INDEX IF EXISTS idx_agents_name_trgm"))

    # ------------------------------------------------------------------
    # Drop pg_trgm extension
    # ------------------------------------------------------------------
    op.execute(sa.text("DROP EXTENSION IF EXISTS pg_trgm"))
