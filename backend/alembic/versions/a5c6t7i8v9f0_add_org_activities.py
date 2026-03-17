"""add org_activities table

Revision ID: a5c6t7i8v9f0
Revises: u1s2a3g4e5a6
Create Date: 2026-03-17
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "a5c6t7i8v9f0"
down_revision = "u1s2a3g4e5a6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "org_activities",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(50), nullable=False),
        sa.Column("target_type", sa.String(30), nullable=False),
        sa.Column("target_id", sa.String(), nullable=True),
        sa.Column("target_name", sa.String(200), nullable=True),
        sa.Column("summary", sa.String(500), nullable=False),
        sa.Column("metadata", JSONB, nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("idx_org_activities_org_created", "org_activities", ["org_id", "created_at"])
    op.create_index("idx_org_activities_org_event", "org_activities", ["org_id", "event_type"])
    op.create_index("idx_org_activities_actor", "org_activities", ["actor_id"])


def downgrade() -> None:
    op.drop_index("idx_org_activities_actor")
    op.drop_index("idx_org_activities_org_event")
    op.drop_index("idx_org_activities_org_created")
    op.drop_table("org_activities")
