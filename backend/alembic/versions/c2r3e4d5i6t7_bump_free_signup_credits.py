"""bump free signup credits 100 → 150

Aligns the database server_default with the new free-tier allowance.
See docs/PRICING.md.

This is a forward-only schema change — existing users are not retroactively
granted extra credits.

Revision ID: c2r3e4d5i6t7
Revises: i1n2d3x4s5p6
Create Date: 2026-05-12
"""

from alembic import op


revision = "c2r3e4d5i6t7"
down_revision = "i1n2d3x4s5p6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("users", "credits", server_default="150")


def downgrade() -> None:
    op.alter_column("users", "credits", server_default="100")
