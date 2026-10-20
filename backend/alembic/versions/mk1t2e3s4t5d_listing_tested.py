"""Gallery listing versions record their own test run (docs/MARKETPLACE_PLAN.md MK1e).

Revision ID: mk1t2e3s4t5d
Revises: mk1g2a3l4l5e
Create Date: 2026-10-20

"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "mk1t2e3s4t5d"
down_revision = "mk1g2a3l4l5e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("listing_versions", sa.Column("tested", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("listing_versions", "tested")
