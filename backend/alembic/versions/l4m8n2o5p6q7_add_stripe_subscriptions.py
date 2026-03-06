"""add stripe subscription columns to users

Revision ID: l4m8n2o5p6q7
Revises: k3l7m1n4o5p6
Create Date: 2026-03-06
"""

from alembic import op
import sqlalchemy as sa

revision: str = "l4m8n2o5p6q7"
down_revision: str = "k3l7m1n4o5p6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("stripe_customer_id", sa.String(255), nullable=True))
    op.add_column("users", sa.Column("stripe_subscription_id", sa.String(255), nullable=True))
    op.add_column("users", sa.Column("subscription_status", sa.String(20), nullable=True))
    op.create_index("ix_users_stripe_customer_id", "users", ["stripe_customer_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_users_stripe_customer_id", table_name="users")
    op.drop_column("users", "subscription_status")
    op.drop_column("users", "stripe_subscription_id")
    op.drop_column("users", "stripe_customer_id")
