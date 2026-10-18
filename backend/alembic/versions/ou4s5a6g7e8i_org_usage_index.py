"""An organization's spending over a period (docs/ORG_PLAN.md O4: the Usage page).

Revision ID: ou4s5a6g7e8i
Revises: oe3m4a5i6l7c
Create Date: 2026-10-18

"""
from alembic import op

revision = "ou4s5a6g7e8i"
down_revision = "oe3m4a5i6l7c"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("idx_credit_transactions_org_created", "credit_transactions", ["org_id", "created_at"],
                    if_not_exists=True)


def downgrade() -> None:
    op.drop_index("idx_credit_transactions_org_created", table_name="credit_transactions", if_exists=True)
