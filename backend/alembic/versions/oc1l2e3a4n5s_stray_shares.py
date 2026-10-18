"""Drop agent shares that never meant anything: on a personal agent, or under
an organization the agent doesn't belong to (the old assign endpoint didn't
check — docs/ORG_PLAN.md F20). Access never read them.

Revision ID: oc1l2e3a4n5s
Revises: or1o2l3e4s5a
Create Date: 2026-10-18

"""
from alembic import op

revision = "oc1l2e3a4n5s"
down_revision = "or1o2l3e4s5a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        DELETE FROM agent_assignments s USING agents a
        WHERE a.id = s.agent_id AND (a.org_id IS NULL OR a.org_id <> s.org_id)
    """)


def downgrade() -> None:
    pass  # nothing to bring back: they gave no access
