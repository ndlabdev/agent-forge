"""Secrets: browser_domains — where the Browser Agent may type a secret.

Revision ID: s3c4r5e6t7b8
Revises: b8r9o0w1s2e3
Create Date: 2026-10-06
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "s3c4r5e6t7b8"
down_revision = "b8r9o0w1s2e3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("secrets", sa.Column("browser_domains", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("secrets", "browser_domains")
