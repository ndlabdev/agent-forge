"""Verified reviews of Gallery listings (docs/MARKETPLACE_PLAN.md MK4).

Revision ID: mk4r2e3v4i5e
Revises: mk4c2o3m4m5u
Create Date: 2026-10-21

"""
import sqlalchemy as sa
from alembic import op

revision = "mk4r2e3v4i5e"
down_revision = "mk4c2o3m4m5u"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "listing_reviews",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("listing_id", sa.String(), sa.ForeignKey("listings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("listing_id", "user_id", name="uq_listing_reviews_listing_user"),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name="ck_listing_reviews_rating"),
    )
    op.create_index("idx_listing_reviews_listing", "listing_reviews", ["listing_id", "created_at"])


def downgrade() -> None:
    op.drop_table("listing_reviews")
