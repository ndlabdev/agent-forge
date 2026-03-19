"""Add server_defaults, FK indexes, and partial indexes

Revision ID: x1y2z3w4v5u6
Revises: t0t1p2s3e4c5
Create Date: 2026-03-19

"""
from alembic import op
import sqlalchemy as sa

revision: str = "x1y2z3w4v5u6"
down_revision: str = "t0t1p2s3e4c5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── Server defaults ──────────────────────────────────────────────────
    # These ALTER COLUMN ... SET DEFAULT operations are non-blocking.

    # agents
    op.alter_column("agents", "total_runs", server_default="0")
    op.alter_column("agents", "success_rate", server_default="0")

    # agent_schedules
    op.alter_column("agent_schedules", "total_runs", server_default="0")

    # custom_tools
    op.alter_column("custom_tools", "timeout_seconds", server_default="15")
    op.alter_column("custom_tools", "is_active", server_default="true")

    # kb_documents
    op.alter_column("kb_documents", "chunk_count", server_default="0")
    op.alter_column("kb_documents", "status", server_default="pending")

    # knowledge_bases
    op.alter_column("knowledge_bases", "total_documents", server_default="0")
    op.alter_column("knowledge_bases", "total_size_bytes", server_default="0")
    op.alter_column("knowledge_bases", "status", server_default="active")
    op.alter_column("knowledge_bases", "is_active", server_default="true")

    # notifications
    op.alter_column("notifications", "is_read", server_default="false")

    # notification_settings
    op.alter_column("notification_settings", "on_success", server_default="true")
    op.alter_column("notification_settings", "on_failure", server_default="true")
    op.alter_column("notification_settings", "on_timeout", server_default="true")
    op.alter_column("notification_settings", "channel_in_app", server_default="true")
    op.alter_column("notification_settings", "channel_email", server_default="false")

    # org_invitations
    op.alter_column("org_invitations", "role", server_default="member")

    # organizations
    op.alter_column("organizations", "credits", server_default="0")
    op.alter_column("organizations", "tier", server_default="business")
    op.alter_column("organizations", "is_active", server_default="true")

    # platform_api_keys
    op.alter_column("platform_api_keys", "is_active", server_default="true")

    # runs
    op.alter_column("runs", "status", server_default="pending")
    op.alter_column("runs", "total_tokens", server_default="0")
    op.alter_column("runs", "total_cost", server_default="0")
    op.alter_column("runs", "credits_used", server_default="0")

    # tools
    op.alter_column("tools", "category", server_default="general")
    op.alter_column("tools", "is_active", server_default="true")
    op.alter_column("tools", "sort_order", server_default="0")

    # usage_alerts
    op.alter_column("usage_alerts", "low_credit_enabled", server_default="true")
    op.alter_column("usage_alerts", "low_credit_threshold", server_default="20")
    op.alter_column("usage_alerts", "monthly_budget_enabled", server_default="false")
    op.alter_column("usage_alerts", "monthly_budget_limit", server_default="0")
    op.alter_column("usage_alerts", "alert_in_app", server_default="true")
    op.alter_column("usage_alerts", "alert_email", server_default="false")

    # users
    op.alter_column("users", "tier", server_default="free")
    op.alter_column("users", "credits", server_default="100")
    op.alter_column("users", "totp_enabled", server_default="false")
    op.alter_column("users", "email_notifications", server_default="true")
    op.alter_column("users", "email_digest", server_default="off")
    op.alter_column("users", "is_verified", server_default="false")
    op.alter_column("users", "is_admin", server_default="false")
    op.alter_column("users", "is_active", server_default="true")

    # user_api_keys
    op.alter_column("user_api_keys", "is_active", server_default="true")

    # webhook_deliveries
    op.alter_column("webhook_deliveries", "success", server_default="false")

    # workflows
    op.alter_column("workflows", "is_active", server_default="true")
    op.alter_column("workflows", "total_runs", server_default="0")

    # workflow_runs
    op.alter_column("workflow_runs", "status", server_default="pending")
    op.alter_column("workflow_runs", "current_step", server_default="0")
    op.alter_column("workflow_runs", "total_credits_used", server_default="0")
    op.alter_column("workflow_runs", "total_cost", server_default="0")

    # ── FK indexes (non-concurrent, safe for small tables) ─────────────
    op.create_index(
        "idx_credit_transactions_user_type_created",
        "credit_transactions",
        ["user_id", "type", "created_at"],
        if_not_exists=True,
    )
    op.create_index(
        "idx_credit_transactions_run",
        "credit_transactions",
        ["run_id"],
        postgresql_where=sa.text("run_id IS NOT NULL"),
        if_not_exists=True,
    )
    op.create_index(
        "idx_notifications_agent",
        "notifications",
        ["agent_id"],
        postgresql_where=sa.text("agent_id IS NOT NULL"),
        if_not_exists=True,
    )
    op.create_index(
        "idx_notifications_run",
        "notifications",
        ["run_id"],
        postgresql_where=sa.text("run_id IS NOT NULL"),
        if_not_exists=True,
    )
    op.create_index(
        "idx_webhook_deliveries_run",
        "webhook_deliveries",
        ["run_id"],
        postgresql_where=sa.text("run_id IS NOT NULL"),
        if_not_exists=True,
    )
    op.create_index(
        "idx_agent_memories_run",
        "agent_memories",
        ["run_id"],
        postgresql_where=sa.text("run_id IS NOT NULL"),
        if_not_exists=True,
    )
    op.create_index(
        "idx_kb_doc_user",
        "kb_documents",
        ["user_id"],
        if_not_exists=True,
    )

    # ── Partial/composite indexes (concurrent, non-blocking) ───────────
    op.execute("COMMIT")

    op.create_index(
        "idx_organizations_active",
        "organizations",
        ["created_at"],
        postgresql_where=sa.text("is_active = true"),
        postgresql_concurrently=True,
        if_not_exists=True,
    )
    op.create_index(
        "idx_org_invitations_org_pending",
        "org_invitations",
        ["org_id", "expires_at"],
        postgresql_where=sa.text("accepted_at IS NULL"),
        postgresql_concurrently=True,
        if_not_exists=True,
    )
    op.create_index(
        "idx_org_members_joined",
        "org_members",
        ["org_id", "joined_at"],
        postgresql_concurrently=True,
        if_not_exists=True,
    )
    op.create_index(
        "idx_runs_completed_at",
        "runs",
        ["user_id", "completed_at"],
        postgresql_where=sa.text("completed_at IS NOT NULL"),
        postgresql_concurrently=True,
        if_not_exists=True,
    )
    op.create_index(
        "idx_webhooks_trigger_active",
        "agent_webhooks",
        ["trigger_token"],
        postgresql_where=sa.text("is_active = true"),
        postgresql_concurrently=True,
        if_not_exists=True,
    )
    op.create_index(
        "idx_webhooks_user_id",
        "agent_webhooks",
        ["user_id"],
        postgresql_concurrently=True,
        if_not_exists=True,
    )
    op.create_index(
        "idx_webhook_deliveries_success",
        "webhook_deliveries",
        ["webhook_id", "success"],
        postgresql_concurrently=True,
        if_not_exists=True,
    )


def downgrade() -> None:
    # ── Drop indexes ─────────────────────────────────────────────────────
    op.drop_index("idx_webhook_deliveries_success", table_name="webhook_deliveries")
    op.drop_index("idx_webhooks_user_id", table_name="agent_webhooks")
    op.drop_index("idx_webhooks_trigger_active", table_name="agent_webhooks")
    op.drop_index("idx_runs_completed_at", table_name="runs")
    op.drop_index("idx_org_members_joined", table_name="org_members")
    op.drop_index("idx_org_invitations_org_pending", table_name="org_invitations")
    op.drop_index("idx_organizations_active", table_name="organizations")
    op.drop_index("idx_kb_doc_user", table_name="kb_documents")
    op.drop_index("idx_agent_memories_run", table_name="agent_memories")
    op.drop_index("idx_webhook_deliveries_run", table_name="webhook_deliveries")
    op.drop_index("idx_notifications_run", table_name="notifications")
    op.drop_index("idx_notifications_agent", table_name="notifications")
    op.drop_index("idx_credit_transactions_run", table_name="credit_transactions")
    op.drop_index("idx_credit_transactions_user_type_created", table_name="credit_transactions")

    # ── Remove server defaults ───────────────────────────────────────────
    op.alter_column("workflow_runs", "total_cost", server_default=None)
    op.alter_column("workflow_runs", "total_credits_used", server_default=None)
    op.alter_column("workflow_runs", "current_step", server_default=None)
    op.alter_column("workflow_runs", "status", server_default=None)
    op.alter_column("workflows", "total_runs", server_default=None)
    op.alter_column("workflows", "is_active", server_default=None)
    op.alter_column("webhook_deliveries", "success", server_default=None)
    op.alter_column("user_api_keys", "is_active", server_default=None)
    op.alter_column("users", "is_active", server_default=None)
    op.alter_column("users", "is_admin", server_default=None)
    op.alter_column("users", "is_verified", server_default=None)
    op.alter_column("users", "email_digest", server_default=None)
    op.alter_column("users", "email_notifications", server_default=None)
    op.alter_column("users", "totp_enabled", server_default=None)
    op.alter_column("users", "credits", server_default=None)
    op.alter_column("users", "tier", server_default=None)
    op.alter_column("usage_alerts", "alert_email", server_default=None)
    op.alter_column("usage_alerts", "alert_in_app", server_default=None)
    op.alter_column("usage_alerts", "monthly_budget_limit", server_default=None)
    op.alter_column("usage_alerts", "monthly_budget_enabled", server_default=None)
    op.alter_column("usage_alerts", "low_credit_threshold", server_default=None)
    op.alter_column("usage_alerts", "low_credit_enabled", server_default=None)
    op.alter_column("tools", "sort_order", server_default=None)
    op.alter_column("tools", "is_active", server_default=None)
    op.alter_column("tools", "category", server_default=None)
    op.alter_column("runs", "credits_used", server_default=None)
    op.alter_column("runs", "total_cost", server_default=None)
    op.alter_column("runs", "total_tokens", server_default=None)
    op.alter_column("runs", "status", server_default=None)
    op.alter_column("platform_api_keys", "is_active", server_default=None)
    op.alter_column("organizations", "is_active", server_default=None)
    op.alter_column("organizations", "tier", server_default=None)
    op.alter_column("organizations", "credits", server_default=None)
    op.alter_column("org_invitations", "role", server_default=None)
    op.alter_column("notification_settings", "channel_email", server_default=None)
    op.alter_column("notification_settings", "channel_in_app", server_default=None)
    op.alter_column("notification_settings", "on_timeout", server_default=None)
    op.alter_column("notification_settings", "on_failure", server_default=None)
    op.alter_column("notification_settings", "on_success", server_default=None)
    op.alter_column("notifications", "is_read", server_default=None)
    op.alter_column("knowledge_bases", "is_active", server_default=None)
    op.alter_column("knowledge_bases", "status", server_default=None)
    op.alter_column("knowledge_bases", "total_size_bytes", server_default=None)
    op.alter_column("knowledge_bases", "total_documents", server_default=None)
    op.alter_column("kb_documents", "status", server_default=None)
    op.alter_column("kb_documents", "chunk_count", server_default=None)
    op.alter_column("custom_tools", "is_active", server_default=None)
    op.alter_column("custom_tools", "timeout_seconds", server_default=None)
    op.alter_column("agent_schedules", "total_runs", server_default=None)
    op.alter_column("agents", "success_rate", server_default=None)
    op.alter_column("agents", "total_runs", server_default=None)
