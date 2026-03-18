"""Add missing FK indexes and composite index for monthly spending.

Revision ID: a1b2c3d4e5f6
Revises: z8b2c6d0e4f5
Create Date: 2026-03-19
"""
from alembic import op

revision = "a1b2c3d4e5f6"
down_revision = "z8b2c6d0e4f5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Composite index for monthly spending queries:
    # WHERE user_id = ? AND type = 'deduction' AND created_at >= ?
    op.create_index(
        "idx_credit_transactions_user_type_created",
        "credit_transactions",
        ["user_id", "type", "created_at"],
        if_not_exists=True,
    )

    # FK cascade indexes — PostgreSQL doesn't auto-index FK columns.
    # Without these, ON DELETE SET NULL / CASCADE requires full table scans.
    op.create_index(
        "idx_credit_transactions_run",
        "credit_transactions",
        ["run_id"],
        postgresql_where="run_id IS NOT NULL",
        if_not_exists=True,
    )
    op.create_index(
        "idx_notifications_agent",
        "notifications",
        ["agent_id"],
        postgresql_where="agent_id IS NOT NULL",
        if_not_exists=True,
    )
    op.create_index(
        "idx_notifications_run",
        "notifications",
        ["run_id"],
        postgresql_where="run_id IS NOT NULL",
        if_not_exists=True,
    )
    op.create_index(
        "idx_webhook_deliveries_run",
        "webhook_deliveries",
        ["run_id"],
        postgresql_where="run_id IS NOT NULL",
        if_not_exists=True,
    )
    op.create_index(
        "idx_agent_memories_run",
        "agent_memories",
        ["run_id"],
        postgresql_where="run_id IS NOT NULL",
        if_not_exists=True,
    )
    op.create_index(
        "idx_kb_doc_user",
        "kb_documents",
        ["user_id"],
        if_not_exists=True,
    )


def downgrade() -> None:
    op.drop_index("idx_kb_doc_user", table_name="kb_documents")
    op.drop_index("idx_agent_memories_run", table_name="agent_memories")
    op.drop_index("idx_webhook_deliveries_run", table_name="webhook_deliveries")
    op.drop_index("idx_notifications_run", table_name="notifications")
    op.drop_index("idx_notifications_agent", table_name="notifications")
    op.drop_index("idx_credit_transactions_run", table_name="credit_transactions")
    op.drop_index("idx_credit_transactions_user_type_created", table_name="credit_transactions")
