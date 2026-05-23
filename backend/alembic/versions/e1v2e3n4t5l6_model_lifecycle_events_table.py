"""Create model_lifecycle_events audit table.

Revision ID: e1v2e3n4t5l6
Revises: n1p2r3i4c5e6
Create Date: 2026-05-12
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision = "e1v2e3n4t5l6"
down_revision = "n1p2r3i4c5e6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "model_lifecycle_events",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("event_type", sa.String(50), nullable=False),
        sa.Column("provider", sa.String(30), nullable=True),
        sa.Column("model_id", sa.String(100), nullable=True),
        sa.Column("severity", sa.String(20), nullable=False, server_default="info"),
        sa.Column("details", JSONB, nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("idx_mle_created", "model_lifecycle_events", ["created_at"])
    op.create_index(
        "idx_mle_event_type",
        "model_lifecycle_events",
        ["event_type", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("idx_mle_event_type", table_name="model_lifecycle_events")
    op.drop_index("idx_mle_created", table_name="model_lifecycle_events")
    op.drop_table("model_lifecycle_events")
