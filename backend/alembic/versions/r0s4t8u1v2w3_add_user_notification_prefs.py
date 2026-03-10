"""Add notification preferences to users table.

Revision ID: r0s4t8u1v2w3
Revises: q9r3s7t0u1v2
Create Date: 2026-03-10
"""
from alembic import op
import sqlalchemy as sa

revision = "r0s4t8u1v2w3"
down_revision = "q9r3s7t0u1v2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("email_notifications", sa.Boolean(), server_default=sa.text("true"), nullable=False))


def downgrade() -> None:
    op.drop_column("users", "email_notifications")
