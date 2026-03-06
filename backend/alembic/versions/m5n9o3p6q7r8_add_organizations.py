"""add organizations, org_members, org_invitations, agent_assignments

Revision ID: m5n9o3p6q7r8
Revises: l4m8n2o5p6q7
Create Date: 2026-03-06
"""

from alembic import op
import sqlalchemy as sa

revision: str = "m5n9o3p6q7r8"
down_revision: str = "l4m8n2o5p6q7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. organizations table
    op.create_table(
        "organizations",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("slug", sa.String(100), nullable=False),
        sa.Column("credits", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tier", sa.String(20), nullable=False, server_default="business"),
        sa.Column("owner_id", sa.String(), nullable=False),
        sa.Column("stripe_customer_id", sa.String(255), nullable=True),
        sa.Column("stripe_subscription_id", sa.String(255), nullable=True),
        sa.Column("subscription_status", sa.String(20), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()")),
        sa.CheckConstraint("credits >= 0", name="ck_organizations_credits_non_negative"),
    )
    op.create_index("ix_organizations_slug", "organizations", ["slug"], unique=True)
    op.create_index("ix_organizations_stripe_customer_id", "organizations", ["stripe_customer_id"], unique=True)

    # 2. org_members table
    op.create_table(
        "org_members",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("invited_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("joined_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.UniqueConstraint("org_id", "user_id", name="uq_org_members_org_user"),
    )
    op.create_index("idx_org_members_user", "org_members", ["user_id"])
    op.create_index("idx_org_members_org", "org_members", ["org_id"])

    # 3. org_invitations table
    op.create_table(
        "org_invitations",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("role", sa.String(20), nullable=False, server_default="member"),
        sa.Column("token", sa.String(64), nullable=False),
        sa.Column("invited_by", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("expires_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()")),
    )
    op.create_index("idx_org_invitations_token", "org_invitations", ["token"], unique=True)
    op.create_index("idx_org_invitations_org", "org_invitations", ["org_id"])
    op.create_index("idx_org_invitations_email", "org_invitations", ["email"])

    # 4. agent_assignments table
    op.create_table(
        "agent_assignments",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agent_id", sa.String(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("assigned_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()")),
        sa.UniqueConstraint("org_id", "agent_id", "user_id", name="uq_agent_assignments"),
    )
    op.create_index("idx_agent_assignments_agent", "agent_assignments", ["agent_id"])
    op.create_index("idx_agent_assignments_user", "agent_assignments", ["user_id"])
    op.create_index("idx_agent_assignments_org_user", "agent_assignments", ["org_id", "user_id"])

    # 5. Add org_id to agents
    op.add_column("agents", sa.Column("org_id", sa.String(), nullable=True))
    op.create_foreign_key("fk_agents_org_id", "agents", "organizations", ["org_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_agents_org_id", "agents", ["org_id"])

    # 6. Add org_id to credit_transactions
    op.add_column("credit_transactions", sa.Column("org_id", sa.String(), nullable=True))
    op.create_foreign_key("fk_credit_transactions_org_id", "credit_transactions", "organizations", ["org_id"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    # credit_transactions
    op.drop_constraint("fk_credit_transactions_org_id", "credit_transactions", type_="foreignkey")
    op.drop_column("credit_transactions", "org_id")

    # agents
    op.drop_index("ix_agents_org_id", table_name="agents")
    op.drop_constraint("fk_agents_org_id", "agents", type_="foreignkey")
    op.drop_column("agents", "org_id")

    # agent_assignments
    op.drop_index("idx_agent_assignments_org_user", table_name="agent_assignments")
    op.drop_index("idx_agent_assignments_user", table_name="agent_assignments")
    op.drop_index("idx_agent_assignments_agent", table_name="agent_assignments")
    op.drop_table("agent_assignments")

    # org_invitations
    op.drop_index("idx_org_invitations_email", table_name="org_invitations")
    op.drop_index("idx_org_invitations_org", table_name="org_invitations")
    op.drop_index("idx_org_invitations_token", table_name="org_invitations")
    op.drop_table("org_invitations")

    # org_members
    op.drop_index("idx_org_members_org", table_name="org_members")
    op.drop_index("idx_org_members_user", table_name="org_members")
    op.drop_table("org_members")

    # organizations
    op.drop_index("ix_organizations_stripe_customer_id", table_name="organizations")
    op.drop_index("ix_organizations_slug", table_name="organizations")
    op.drop_table("organizations")
