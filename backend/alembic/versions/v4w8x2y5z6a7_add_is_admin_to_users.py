"""Add is_admin to users table.

Revision ID: v4w8x2y5z6a7
Revises: u3v7w1x4y5z6
Create Date: 2026-03-10

"""
from alembic import op
import sqlalchemy as sa

revision = "v4w8x2y5z6a7"
down_revision = "u3v7w1x4y5z6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_admin", sa.Boolean(), server_default="false", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("users", "is_admin")
