"""Add needs_pricing flag to ai_models for auto-discovered rows.

The weekly catalog poll inserts new provider model IDs as is_active=false +
needs_pricing=true so an admin can review and set pricing before activating.

Revision ID: n1p2r3i4c5e6
Revises: m3d4l5r6f7r8
Create Date: 2026-05-12
"""
from alembic import op
import sqlalchemy as sa


revision = "n1p2r3i4c5e6"
down_revision = "m3d4l5r6f7r8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ai_models",
        sa.Column(
            "needs_pricing",
            sa.Boolean(),
            nullable=False,
            server_default="false",
        ),
    )


def downgrade() -> None:
    op.drop_column("ai_models", "needs_pricing")
