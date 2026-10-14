"""What a schedule knows about its runs: last outcome, failures in a row, why
it is paused, what it skipped, how its results are delivered, its name.

Revision ID: wm3s4c5h6e7d
Revises: wl2d3r4a5f6t
Create Date: 2026-10-15

"""
import sqlalchemy as sa
from alembic import op

revision = "wm3s4c5h6e7d"
down_revision = "wl2d3r4a5f6t"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Nullable or with a constant default: nothing is rewritten.
    op.add_column("agent_schedules", sa.Column("name", sa.String(100), nullable=True))
    op.add_column("agent_schedules", sa.Column(
        "last_run_id", sa.String(), sa.ForeignKey("runs.id", ondelete="SET NULL"), nullable=True))
    op.add_column("agent_schedules", sa.Column("last_status", sa.String(20), nullable=True))
    op.add_column("agent_schedules", sa.Column(
        "consecutive_failures", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("agent_schedules", sa.Column("paused_reason", sa.String(20), nullable=True))
    op.add_column("agent_schedules", sa.Column("paused_detail", sa.Text(), nullable=True))
    op.add_column("agent_schedules", sa.Column("skipped_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("agent_schedules", sa.Column("last_skipped_at", sa.TIMESTAMP(timezone=True), nullable=True))
    op.add_column("agent_schedules", sa.Column("last_skip_reason", sa.String(20), nullable=True))
    # A skip streak is told about once: set when told, cleared when the schedule runs.
    op.add_column("agent_schedules", sa.Column("skip_notified", sa.Boolean(), nullable=False, server_default="false"))
    op.add_column("agent_schedules", sa.Column("deliver", sa.String(10), nullable=False, server_default="in_app"))
    op.add_column("agent_schedules", sa.Column("deliver_on", sa.String(10), nullable=False, server_default="always"))
    # Schedules of one person, for the per-account limit and the org pause.
    op.create_index("idx_schedules_user", "agent_schedules", ["user_id"])


def downgrade() -> None:
    op.drop_index("idx_schedules_user", table_name="agent_schedules")
    for col in ("deliver_on", "deliver", "skip_notified", "last_skip_reason", "last_skipped_at", "skipped_count",
                "paused_detail", "paused_reason", "consecutive_failures", "last_status", "last_run_id", "name"):
        op.drop_column("agent_schedules", col)
