"""add organization review indexes

Revision ID: n6o0p4q7r8s9
Revises: m5n9o3p6q7r8
Create Date: 2026-03-06
"""

from alembic import op

revision: str = "n6o0p4q7r8s9"
down_revision: str = "m5n9o3p6q7r8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("idx_organizations_owner_id", "organizations", ["owner_id"])
    op.create_index("idx_credit_transactions_org", "credit_transactions", ["org_id"])


def downgrade() -> None:
    op.drop_index("idx_credit_transactions_org", table_name="credit_transactions")
    op.drop_index("idx_organizations_owner_id", table_name="organizations")
