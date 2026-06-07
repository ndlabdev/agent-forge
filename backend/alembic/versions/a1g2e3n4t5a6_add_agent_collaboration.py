"""agent-to-agent collaboration: run tree (parent/root/depth) + agents.collaboration_config

Revision ID: a1g2e3n4t5a6
Revises: p2l3a4g5e6n7
Create Date: 2026-06-07
"""

from alembic import op
import sqlalchemy as sa


revision = "a1g2e3n4t5a6"
down_revision = "p2l3a4g5e6n7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── runs: delegation tree columns ───────────────────────────
    op.add_column("runs", sa.Column("parent_run_id", sa.String(), nullable=True))
    op.add_column("runs", sa.Column("root_run_id", sa.String(), nullable=True))
    op.add_column(
        "runs",
        sa.Column("depth", sa.SmallInteger(), server_default="0", nullable=False),
    )

    # Self-referential FKs — a deleted parent/root nulls the link, never cascades
    # away a child run's history.
    op.create_foreign_key(
        "fk_runs_parent_run", "runs", "runs",
        ["parent_run_id"], ["id"], ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_runs_root_run", "runs", "runs",
        ["root_run_id"], ["id"], ondelete="SET NULL",
    )

    # Partial indexes — stay tiny because the vast majority of runs are top-level
    # (parent/root NULL) and never indexed here.
    op.create_index(
        "idx_runs_parent", "runs", ["parent_run_id"],
        postgresql_where=sa.text("parent_run_id IS NOT NULL"),
    )
    op.create_index(
        "idx_runs_root", "runs", ["root_run_id", "created_at"],
        postgresql_where=sa.text("root_run_id IS NOT NULL"),
    )

    # ── agents: collaboration config (mirrors approval_config) ───
    op.add_column(
        "agents",
        sa.Column("collaboration_config", sa.dialects.postgresql.JSONB(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("agents", "collaboration_config")
    op.drop_index("idx_runs_root", table_name="runs")
    op.drop_index("idx_runs_parent", table_name="runs")
    op.drop_constraint("fk_runs_root_run", "runs", type_="foreignkey")
    op.drop_constraint("fk_runs_parent_run", "runs", type_="foreignkey")
    op.drop_column("runs", "depth")
    op.drop_column("runs", "root_run_id")
    op.drop_column("runs", "parent_run_id")
