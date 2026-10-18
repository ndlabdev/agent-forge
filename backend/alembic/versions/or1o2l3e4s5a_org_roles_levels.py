"""Organization roles that mean something, and how far an agent is shared
(docs/ORG_PLAN.md O1).

- Roles: owner, admin, member, viewer. "editor" (and anything else) becomes
  "member"; a CHECK keeps it so.
- agent_assignments.level: use (run and chat), automate (also schedules,
  webhooks, widgets — unattended runs on the organization's credits) or
  manage (also its settings). Existing shares become "automate": what they
  could do before, minus changing the agent.
- Whoever made an organization's agent and is a member (not owner/admin,
  who manage every agent anyway; not a viewer) gets "manage" on it, as a
  share an admin can take back.
- approval_requests.for_managers: the request waits for the agent's
  managers, not for the person whose run it is.

Revision ID: or1o2l3e4s5a
Revises: os0r1g2s3c4p
Create Date: 2026-10-18

"""
import sqlalchemy as sa
from alembic import op

revision = "or1o2l3e4s5a"
down_revision = "os0r1g2s3c4p"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE org_members SET role = 'member' WHERE role NOT IN ('owner', 'admin', 'member', 'viewer')")
    op.create_check_constraint("ck_org_members_role", "org_members", "role IN ('owner', 'admin', 'member', 'viewer')")
    op.execute("UPDATE org_invitations SET role = 'member' WHERE role NOT IN ('admin', 'member', 'viewer')")

    op.add_column("agent_assignments", sa.Column("level", sa.String(10), nullable=False, server_default="automate"))
    op.create_check_constraint("ck_agent_assignments_level", "agent_assignments", "level IN ('use', 'automate', 'manage')")
    op.execute("""
        INSERT INTO agent_assignments (id, org_id, agent_id, user_id, level, assigned_at)
        SELECT gen_random_uuid()::text, a.org_id, a.id, a.user_id, 'manage', now()
        FROM agents a
        JOIN org_members m ON m.org_id = a.org_id AND m.user_id = a.user_id AND m.role = 'member'
        WHERE a.org_id IS NOT NULL AND a.is_active
        ON CONFLICT ON CONSTRAINT uq_agent_assignments DO UPDATE SET level = 'manage'
    """)

    op.add_column("approval_requests", sa.Column("for_managers", sa.Boolean(), nullable=False,
                                                 server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("approval_requests", "for_managers")
    op.drop_constraint("ck_agent_assignments_level", "agent_assignments", type_="check")
    op.drop_column("agent_assignments", "level")
    op.drop_constraint("ck_org_members_role", "org_members", type_="check")
