"""Add workflows and workflow_runs tables

Revision ID: h0i4j8k1l2m3
Revises: g9h3i7j0k1l2
Create Date: 2026-03-04

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'h0i4j8k1l2m3'
down_revision: str = 'g9h3i7j0k1l2'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'workflows',
        sa.Column('id', sa.String(), primary_key=True),
        sa.Column('user_id', sa.String(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('steps', postgresql.JSONB(), server_default='[]', nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
        sa.Column('total_runs', sa.Integer(), server_default='0', nullable=False),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('idx_workflows_user_created', 'workflows', ['user_id', 'created_at'])

    op.create_table(
        'workflow_runs',
        sa.Column('id', sa.String(), primary_key=True),
        sa.Column('workflow_id', sa.String(), sa.ForeignKey('workflows.id', ondelete='CASCADE'), nullable=False),
        sa.Column('user_id', sa.String(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('input', sa.Text(), nullable=False),
        sa.Column('status', sa.String(20), server_default='pending', nullable=False),
        sa.Column('current_step', sa.Integer(), server_default='0', nullable=False),
        sa.Column('total_steps', sa.Integer(), nullable=False),
        sa.Column('result', sa.Text(), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('total_credits_used', sa.Integer(), server_default='0', nullable=False),
        sa.Column('total_cost', sa.DECIMAL(10, 6), server_default='0', nullable=False),
        sa.Column('duration_ms', sa.Integer(), nullable=True),
        sa.Column('started_at', sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('completed_at', sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('idx_workflow_runs_workflow', 'workflow_runs', ['workflow_id'])
    op.create_index('idx_workflow_runs_user', 'workflow_runs', ['user_id'])
    op.create_index(
        'idx_workflow_runs_active', 'workflow_runs', ['status'],
        postgresql_where=sa.text("status IN ('pending', 'running')"),
    )

    op.add_column('runs', sa.Column(
        'workflow_run_id', sa.String(),
        sa.ForeignKey('workflow_runs.id', ondelete='SET NULL'),
        nullable=True,
    ))


def downgrade() -> None:
    op.drop_column('runs', 'workflow_run_id')
    op.drop_index('idx_workflow_runs_active', table_name='workflow_runs')
    op.drop_index('idx_workflow_runs_user', table_name='workflow_runs')
    op.drop_index('idx_workflow_runs_workflow', table_name='workflow_runs')
    op.drop_table('workflow_runs')
    op.drop_index('idx_workflows_user_created', table_name='workflows')
    op.drop_table('workflows')
