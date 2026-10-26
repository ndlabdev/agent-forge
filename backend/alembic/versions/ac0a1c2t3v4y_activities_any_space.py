"""Activity in any space (docs/ACTIVITY_PLAN.md, AC0).

``org_activities`` becomes ``activities``: an organization's changes as before,
and now your own (``org_id`` NULL, seen only by the person who made them).
``agent_id`` says which agent a change was about, for the agent filter.

Revision ID: ac0a1c2t3v4y
Revises: mn0n1o2t3i4f
Create Date: 2026-10-26

"""
import sqlalchemy as sa
from alembic import op

revision = "ac0a1c2t3v4y"
down_revision = "mn0n1o2t3i4f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.rename_table("org_activities", "activities")
    op.execute("ALTER INDEX org_activities_pkey RENAME TO activities_pkey")
    op.execute("ALTER INDEX idx_org_activities_actor RENAME TO idx_activities_actor")
    op.execute("ALTER INDEX idx_org_activities_org_created RENAME TO idx_activities_org_created")
    op.execute("ALTER INDEX idx_org_activities_org_event RENAME TO idx_activities_org_event")
    op.alter_column("activities", "org_id", nullable=True)
    op.add_column("activities", sa.Column("agent_id", sa.String(), nullable=True))
    # Old rows about an agent name it as their target.
    op.execute("UPDATE activities SET agent_id = target_id WHERE target_type = 'agent' AND target_id IS NOT NULL")
    op.create_index("idx_activities_personal", "activities", ["actor_id", "created_at"],
                    postgresql_where=sa.text("org_id IS NULL"))
    op.create_index("idx_activities_agent", "activities", ["agent_id", "created_at"],
                    postgresql_where=sa.text("agent_id IS NOT NULL"))


def downgrade() -> None:
    op.drop_index("idx_activities_agent", table_name="activities")
    op.drop_index("idx_activities_personal", table_name="activities")
    op.execute("DELETE FROM activities WHERE org_id IS NULL")
    op.drop_column("activities", "agent_id")
    op.alter_column("activities", "org_id", nullable=False)
    op.execute("ALTER INDEX idx_activities_org_event RENAME TO idx_org_activities_org_event")
    op.execute("ALTER INDEX idx_activities_org_created RENAME TO idx_org_activities_org_created")
    op.execute("ALTER INDEX idx_activities_actor RENAME TO idx_org_activities_actor")
    op.execute("ALTER INDEX activities_pkey RENAME TO org_activities_pkey")
    op.rename_table("activities", "org_activities")
