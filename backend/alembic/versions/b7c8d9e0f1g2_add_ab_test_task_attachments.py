"""Add task_attachments JSONB column to ab_tests table.

Revision ID: b7c8d9e0f1g2
Revises: a1b2t3e4s5t6
Create Date: 2026-03-21

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "b7c8d9e0f1g2"
down_revision = "a1b2t3e4s5t6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ab_tests", sa.Column("task_attachments", JSONB, nullable=True))


def downgrade() -> None:
    op.drop_column("ab_tests", "task_attachments")
