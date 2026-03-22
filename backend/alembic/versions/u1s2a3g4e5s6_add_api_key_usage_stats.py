"""add api key usage stats

Revision ID: u1s2a3g4e5s6
Revises: b7c8d9e0f1g2
Create Date: 2026-03-22
"""

from alembic import op
import sqlalchemy as sa


revision = "u1s2a3g4e5s6"
down_revision = "b7c8d9e0f1g2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("platform_api_keys", sa.Column("request_count", sa.Integer(), server_default="0", nullable=False))
    op.add_column("platform_api_keys", sa.Column("error_count", sa.Integer(), server_default="0", nullable=False))


def downgrade() -> None:
    op.drop_column("platform_api_keys", "error_count")
    op.drop_column("platform_api_keys", "request_count")
