"""Who shared an agent with someone (docs/ORG_PLAN.md O2: the app says
"shared by …").

Revision ID: os2h3a4r5e6d
Revises: oc1l2e3a4n5s
Create Date: 2026-10-18

"""
import sqlalchemy as sa
from alembic import op

revision = "os2h3a4r5e6d"
down_revision = "oc1l2e3a4n5s"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agent_assignments", sa.Column(
        "shared_by", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))


def downgrade() -> None:
    op.drop_column("agent_assignments", "shared_by")
