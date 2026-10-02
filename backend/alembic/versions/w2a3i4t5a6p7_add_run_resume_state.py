"""Resumable approvals: runs.resume_state + 'waiting_approval' in active-run indexes.

- runs.resume_state: nullable JSONB, no default → metadata-only ALTER.
- idx_runs_status / idx_runs_user_status are partial indexes on the active
  statuses. RunStatus.ACTIVE now includes 'waiting_approval', so a query on
  ACTIVE no longer matches the old predicate and could not use these indexes.
  Each is rebuilt CONCURRENTLY under a temporary name, the old one dropped and
  the new one renamed (MIGRATION_POLICY rule 1 — runs is a large table).

Revision ID: w2a3i4t5a6p7
Revises: r5f6c7l8a9u0
Create Date: 2026-10-02
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "w2a3i4t5a6p7"
down_revision = "r5f6c7l8a9u0"
branch_labels = None
depends_on = None


_NEW_WHERE = "status IN ('pending', 'running', 'waiting_approval')"
_OLD_WHERE = "status IN ('pending', 'running')"
_INDEXES = (
    ("idx_runs_status", ["status"]),
    ("idx_runs_user_status", ["user_id", "status"]),
)


def _swap_indexes(where: str) -> None:
    with op.get_context().autocommit_block():
        for name, cols in _INDEXES:
            tmp = f"{name}_tmp"
            op.execute(f"DROP INDEX CONCURRENTLY IF EXISTS {tmp}")
            op.create_index(
                tmp, "runs", cols,
                postgresql_where=sa.text(where),
                postgresql_concurrently=True,
            )
            op.execute(f"DROP INDEX CONCURRENTLY IF EXISTS {name}")
            op.execute(f"ALTER INDEX {tmp} RENAME TO {name}")


def upgrade() -> None:
    op.add_column("runs", sa.Column("resume_state", postgresql.JSONB(), nullable=True))
    _swap_indexes(_NEW_WHERE)


def downgrade() -> None:
    # A paused run can't be represented by the old schema, so fail it rather
    # than leave it dangling. Its reserved credits are NOT refunded here (that
    # needs app code) — drain paused runs (decide their approvals) before
    # downgrading.
    op.execute(
        "UPDATE runs SET status = 'error', "
        "error_message = 'Run was paused for approval during a schema downgrade', "
        "completed_at = now() WHERE status = 'waiting_approval'"
    )
    _swap_indexes(_OLD_WHERE)
    op.drop_column("runs", "resume_state")
