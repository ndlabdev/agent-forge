"""Add agent versioning

Revision ID: j2k6l0m3n4o5
Revises: i1j5k9l2m3n4
Create Date: 2026-03-05

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision: str = 'j2k6l0m3n4o5'
down_revision: str = 'i1j5k9l2m3n4'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add version column to agents
    op.add_column('agents', sa.Column('version', sa.Integer(), server_default='1', nullable=False))

    # Create agent_versions table
    op.create_table(
        'agent_versions',
        sa.Column('id', sa.String(), primary_key=True),
        sa.Column('agent_id', sa.String(), sa.ForeignKey('agents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('description', sa.Text()),
        sa.Column('system_prompt', sa.Text(), nullable=False),
        sa.Column('model_preference', sa.String(50), nullable=False),
        sa.Column('tools', JSONB(), server_default='[]'),
        sa.Column('max_steps', sa.Integer(), nullable=False),
        sa.Column('max_budget', sa.DECIMAL(10, 4), nullable=False),
        sa.Column('is_public', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )
    op.create_index('idx_agent_versions_agent_version', 'agent_versions', ['agent_id', 'version'], unique=True)
    op.create_index('idx_agent_versions_agent_created', 'agent_versions', ['agent_id', 'created_at'])


def downgrade() -> None:
    op.drop_index('idx_agent_versions_agent_created', table_name='agent_versions')
    op.drop_index('idx_agent_versions_agent_version', table_name='agent_versions')
    op.drop_table('agent_versions')
    op.drop_column('agents', 'version')
