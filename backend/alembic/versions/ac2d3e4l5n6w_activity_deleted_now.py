"""Activity from the records: an agent deleted for good at once wasn't first
moved to the trash (docs/ACTIVITY_PLAN.md Q5).

"Delete now" sets an agent's deleted_at and purged_at to the same moment;
the lines ac1h2i3s4t5y made from the records said both "moved to the trash"
and "deleted for good", in either order. The first goes.

Revision ID: ac2d3e4l5n6w
Revises: ac1h2i3s4t5y
Create Date: 2026-10-26

"""
from alembic import op

revision = "ac2d3e4l5n6w"
down_revision = "ac1h2i3s4t5y"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        DELETE FROM activities t
        USING agents g
        WHERE t.event_type = 'agent.trashed' AND t.metadata ? 'from_records'
          AND g.id = t.target_id AND g.purged_at IS NOT NULL
          AND g.purged_at - g.deleted_at < interval '1 second'
    """)


def downgrade() -> None:
    pass  # the lines it took out said what didn't happen
