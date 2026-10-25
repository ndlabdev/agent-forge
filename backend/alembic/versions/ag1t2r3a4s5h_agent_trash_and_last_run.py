"""Agents: when they last ran, and a 30-day trash (docs/AGENTS_UI_PLAN.md AG1, §7).

- last_run_at: when a run of the agent last finished — the list sorts by it
  ("Recently used"). Filled in from runs for existing agents.
- deleted_at / deleted_by: when and by whom it was deleted; it can be
  restored for 30 days. Agents deleted before this have neither (their memory
  is already gone): they stay deleted.
- purged_at: its memory was removed (30 days on, or "Delete now"); it can't be
  restored any more. The row itself stays: runs reference it (ON DELETE CASCADE).

Revision ID: ag1t2r3a4s5h
Revises: kb1s2t3a4t5s
Create Date: 2026-10-25

"""
import sqlalchemy as sa
from alembic import op

revision = "ag1t2r3a4s5h"
down_revision = "kb1s2t3a4t5s"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agents", sa.Column("last_run_at", sa.TIMESTAMP(timezone=True), nullable=True))
    op.add_column("agents", sa.Column("deleted_at", sa.TIMESTAMP(timezone=True), nullable=True))
    op.add_column("agents", sa.Column("deleted_by", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"),
                                      nullable=True))
    op.add_column("agents", sa.Column("purged_at", sa.TIMESTAMP(timezone=True), nullable=True))
    # The trash: deleted, not purged yet (the list of restorable agents, the purge job).
    op.create_index("idx_agents_trash", "agents", ["deleted_at"],
                    postgresql_where=sa.text("is_active = false AND deleted_at IS NOT NULL AND purged_at IS NULL"))
    op.execute("""
        UPDATE agents SET last_run_at = r.last
        FROM (SELECT agent_id, max(created_at) AS last FROM runs GROUP BY agent_id) r
        WHERE r.agent_id = agents.id
    """)


def downgrade() -> None:
    op.drop_index("idx_agents_trash", table_name="agents")
    op.drop_column("agents", "purged_at")
    op.drop_column("agents", "deleted_by")
    op.drop_column("agents", "deleted_at")
    op.drop_column("agents", "last_run_at")
