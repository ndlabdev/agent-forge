"""Add attachments column to runs table.

Revision ID: z8b2c6d0e4f5
Revises: y7a1b5c9d2e3
Create Date: 2026-03-12

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "z8b2c6d0e4f5"
down_revision = "y7a1b5c9d2e3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("attachments", JSONB, nullable=True))


def downgrade() -> None:
    op.drop_column("runs", "attachments")
