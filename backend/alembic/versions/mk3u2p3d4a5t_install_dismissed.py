"""Gallery updates (docs/MARKETPLACE_PLAN.md MK3): a version the installer skipped.

Revision ID: mk3u2p3d4a5t
Revises: mk1t2e3s4t5d
Create Date: 2026-10-21

"""
import sqlalchemy as sa
from alembic import op

revision = "mk3u2p3d4a5t"
down_revision = "mk1t2e3s4t5d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("listing_installs", sa.Column("dismissed_version", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("listing_installs", "dismissed_version")
