"""add marketplace support (clone_count + public index)

Revision ID: k3l7m1n4o5p6
Revises: j2k6l0m3n4o5
Create Date: 2025-01-01 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = "k3l7m1n4o5p6"
down_revision = "j2k6l0m3n4o5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agents", sa.Column("clone_count", sa.Integer(), server_default="0", nullable=False))

    op.create_index(
        "idx_agents_public_active",
        "agents",
        ["created_at", "id"],
        postgresql_where="is_public = true AND is_active = true",
    )


def downgrade() -> None:
    op.drop_index("idx_agents_public_active", table_name="agents")
    op.drop_column("agents", "clone_count")
