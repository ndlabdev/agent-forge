"""Notes shared by the agents of a delegation tree (tools/shared_state.py).

run_shared_state: one row per (root run, key) — the value, its version, and
who wrote it last. Deleted with the root run.

Revision ID: ss1h2a3r4e5d
Revises: cn1a2p3p4s5k
Create Date: 2026-11-23

"""
import sqlalchemy as sa
from alembic import op

revision = "ss1h2a3r4e5d"
down_revision = "cn1a2p3p4s5k"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "run_shared_state",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("root_run_id", sa.String(), sa.ForeignKey("runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("key", sa.String(64), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("written_by_run_id", sa.String(), sa.ForeignKey("runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("written_by_agent", sa.String(200), nullable=True),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("idx_run_shared_state_key", "run_shared_state", ["root_run_id", "key"], unique=True)


def downgrade() -> None:
    op.drop_index("idx_run_shared_state_key", table_name="run_shared_state")
    op.drop_table("run_shared_state")
