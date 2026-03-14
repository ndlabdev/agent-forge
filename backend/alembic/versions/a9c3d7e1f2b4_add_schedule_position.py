"""add schedule position column

Revision ID: a9c3d7e1f2b4
Revises: z8b2c6d0e4f5
Create Date: 2026-03-13

"""
from alembic import op
import sqlalchemy as sa

revision = "a9c3d7e1f2b4"
down_revision = "z8b2c6d0e4f5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "agent_schedules",
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("agent_schedules", "position")
