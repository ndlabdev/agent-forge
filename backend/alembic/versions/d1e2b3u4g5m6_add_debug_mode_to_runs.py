"""add debug_mode to runs

Revision ID: d1e2b3u4g5m6
Revises: a1p2r3v4l5s6
Create Date: 2026-04-09
"""

from alembic import op
import sqlalchemy as sa


revision = "d1e2b3u4g5m6"
down_revision = "a1p2r3v4l5s6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("debug_mode", sa.Boolean(), server_default="false", nullable=False))


def downgrade() -> None:
    op.drop_column("runs", "debug_mode")
