"""Add indexes on runs.schedule_id and runs.workflow_run_id

Revision ID: i1j5k9l2m3n4
Revises: h0i4j8k1l2m3
Create Date: 2026-03-04

"""
from alembic import op

revision: str = 'i1j5k9l2m3n4'
down_revision: str = 'h0i4j8k1l2m3'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        'idx_runs_schedule',
        'runs',
        ['schedule_id'],
        postgresql_where="schedule_id IS NOT NULL",
    )
    op.create_index(
        'idx_runs_workflow_run',
        'runs',
        ['workflow_run_id'],
        postgresql_where="workflow_run_id IS NOT NULL",
    )


def downgrade() -> None:
    op.drop_index('idx_runs_workflow_run', table_name='runs')
    op.drop_index('idx_runs_schedule', table_name='runs')
