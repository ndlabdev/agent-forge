"""add schedule position column

Revision ID: a9c3d7e1f2b4
Revises: c3d4e5f6a7b8
Create Date: 2026-03-13

"""
from alembic import op
import sqlalchemy as sa

revision = "a9c3d7e1f2b4"
down_revision = "c3d4e5f6a7b8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "agent_schedules",
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("agent_schedules", "position")
