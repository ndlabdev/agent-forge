"""Add agent_schedules table

Revision ID: b4c8d2e3f5a6
Revises: a3b7c9d1e2f4
Create Date: 2026-03-02

"""
from alembic import op
import sqlalchemy as sa

revision: str = 'b4c8d2e3f5a6'
down_revision: str = 'a3b7c9d1e2f4'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'agent_schedules',
        sa.Column('id', sa.String(), primary_key=True),
        sa.Column('agent_id', sa.String(), sa.ForeignKey('agents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('user_id', sa.String(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('cron_expression', sa.String(100), nullable=False),
        sa.Column('task_description', sa.Text(), nullable=False),
        sa.Column('timezone', sa.String(50), server_default='UTC'),
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('true')),
        sa.Column('next_run_at', sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('last_run_at', sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('total_runs', sa.Integer(), server_default='0'),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )

    op.create_index(
        'idx_schedules_next_run', 'agent_schedules', ['next_run_at'],
        postgresql_where=sa.text('is_active = true'),
    )

    # Add schedule_id to runs table for tracking scheduled runs
    op.add_column(
        'runs',
        sa.Column('schedule_id', sa.String(), sa.ForeignKey('agent_schedules.id', ondelete='SET NULL'), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('runs', 'schedule_id')
    op.drop_index('idx_schedules_next_run', table_name='agent_schedules')
    op.drop_table('agent_schedules')
