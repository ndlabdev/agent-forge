"""Evals run like batches: their cases are the queue.

``eval_case_results`` rows are made when an eval starts, one per case, with
the case as it was (``case_def``) — editing the suite meanwhile changes
nothing in a run under way. ``status``: pending → running → success / error /
timeout (scored), or cancelled. ``eval_runs.concurrency``: cases run at once.

Revision ID: wg7e8v9a0l1q
Revises: wf6p7e8o9p0l
Create Date: 2026-10-14
"""
from alembic import op


revision = "wg7e8v9a0l1q"
down_revision = "wf6p7e8o9p0l"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE eval_runs ADD COLUMN IF NOT EXISTS concurrency INTEGER NOT NULL DEFAULT 3")
    op.execute("ALTER TABLE eval_case_results ADD COLUMN IF NOT EXISTS case_def JSONB")
    with op.get_context().autocommit_block():
        op.execute("CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_eval_case_results_open "
                   "ON eval_case_results (eval_run_id, status) WHERE status IN ('pending', 'running')")


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS idx_eval_case_results_open")
    op.execute("ALTER TABLE eval_case_results DROP COLUMN IF EXISTS case_def")
    op.execute("ALTER TABLE eval_runs DROP COLUMN IF EXISTS concurrency")
