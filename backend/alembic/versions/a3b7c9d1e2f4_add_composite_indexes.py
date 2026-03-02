"""add composite indexes for query performance

Revision ID: a3b7c9d1e2f4
Revises: 12a858eeaf24
Create Date: 2026-03-02 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'a3b7c9d1e2f4'
down_revision: Union[str, Sequence[str], None] = '12a858eeaf24'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add composite indexes for common query patterns."""
    # BYOK lookup: checked on every run creation
    op.create_index(
        "idx_user_api_keys_user_provider_active",
        "user_api_keys",
        ["user_id", "provider"],
        postgresql_where="is_active = true",
    )

    # Concurrent run count: WHERE user_id = ? AND status IN ('pending', 'running')
    op.create_index(
        "idx_runs_user_status",
        "runs",
        ["user_id", "status"],
        postgresql_where="status IN ('pending', 'running')",
    )

    # Agent listing with pagination: WHERE user_id = ? AND is_active ORDER BY created_at DESC
    op.create_index(
        "idx_agents_user_created",
        "agents",
        ["user_id", "created_at"],
        postgresql_where="is_active = true",
    )

    # Memory listing with pagination: WHERE agent_id = ? ORDER BY created_at DESC
    op.create_index(
        "idx_agent_memories_agent_created",
        "agent_memories",
        ["agent_id", "created_at"],
    )


def downgrade() -> None:
    """Remove composite indexes."""
    op.drop_index("idx_agent_memories_agent_created", table_name="agent_memories")
    op.drop_index("idx_agents_user_created", table_name="agents")
    op.drop_index("idx_runs_user_status", table_name="runs")
    op.drop_index("idx_user_api_keys_user_provider_active", table_name="user_api_keys")
