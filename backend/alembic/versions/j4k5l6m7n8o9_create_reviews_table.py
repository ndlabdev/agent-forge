"""Create reviews table for marketplace ratings

Revision ID: j4k5l6m7n8o9
Revises: i3j4k5l6m7n8
Create Date: 2026-03-17

"""

from alembic import op
import sqlalchemy as sa

revision: str = "j4k5l6m7n8o9"
down_revision: str = "i3j4k5l6m7n8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reviews",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("agent_id", sa.String(), sa.ForeignKey("agents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rating", sa.SmallInteger(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("is_edited", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("agent_id", "user_id", name="uq_reviews_agent_user"),
        sa.CheckConstraint("rating >= 1 AND rating <= 5", name="ck_reviews_rating_range"),
    )
    op.create_index("idx_reviews_agent_created", "reviews", ["agent_id", "created_at"])
    op.create_index("idx_reviews_user", "reviews", ["user_id"])

    # Add cached rating columns to agents for fast marketplace queries
    op.add_column("agents", sa.Column("avg_rating", sa.Numeric(3, 2), server_default="0", nullable=False))
    op.add_column("agents", sa.Column("review_count", sa.Integer(), server_default="0", nullable=False))


def downgrade() -> None:
    op.drop_column("agents", "review_count")
    op.drop_column("agents", "avg_rating")
    op.drop_index("idx_reviews_user", table_name="reviews")
    op.drop_index("idx_reviews_agent_created", table_name="reviews")
    op.drop_table("reviews")
