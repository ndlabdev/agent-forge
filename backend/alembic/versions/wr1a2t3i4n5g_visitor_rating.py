"""A widget visitor's thumbs up / down on an answer — kept apart from the
owner's own rating, which Auto-Optimize learns from.

Revision ID: wr1a2t3i4n5g
Revises: wv1s2i3t4o5r
Create Date: 2026-10-16

"""
import sqlalchemy as sa
from alembic import op

revision = "wr1a2t3i4n5g"
down_revision = "wv1s2i3t4o5r"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("visitor_rating", sa.SmallInteger(), nullable=True))


def downgrade() -> None:
    op.drop_column("runs", "visitor_rating")
