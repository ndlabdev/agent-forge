"""An API key reaches one space: its owner's personal agents, or one
organization's (docs/ORG_PLAN.md O3e). Keys made before stay personal.

Revision ID: ok3e4y5o6r7g
Revises: oi3n4v5i6t7e
Create Date: 2026-10-18

"""
import sqlalchemy as sa
from alembic import op

revision = "ok3e4y5o6r7g"
down_revision = "oi3n4v5i6t7e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("platform_api_keys", sa.Column(
        "org_id", sa.String(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True))
    op.create_index("ix_platform_api_keys_org_id", "platform_api_keys", ["org_id"])


def downgrade() -> None:
    op.drop_index("ix_platform_api_keys_org_id", table_name="platform_api_keys")
    op.drop_column("platform_api_keys", "org_id")
