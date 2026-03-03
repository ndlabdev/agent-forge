"""Add agent_webhooks table

Revision ID: e7f1g5h8i9j0
Revises: d6e0f4g7h8i9
Create Date: 2026-03-03

"""
from alembic import op
import sqlalchemy as sa

revision: str = 'e7f1g5h8i9j0'
down_revision: str = 'd6e0f4g7h8i9'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'agent_webhooks',
        sa.Column('id', sa.String(), primary_key=True),
        sa.Column('agent_id', sa.String(), sa.ForeignKey('agents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('user_id', sa.String(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('trigger_token', sa.String(), unique=True, nullable=False),
        sa.Column('callback_url', sa.String(2048), nullable=True),
        sa.Column('callback_secret', sa.String(), nullable=True),
        sa.Column('events', sa.dialects.postgresql.JSONB(), server_default='["success", "error", "timeout"]'),
        sa.Column('is_active', sa.Boolean(), server_default='true'),
        sa.Column('last_triggered_at', sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('last_callback_at', sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('total_triggers', sa.Integer(), server_default='0'),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )

    op.create_index('idx_webhooks_agent_id', 'agent_webhooks', ['agent_id'])
    op.create_index('idx_webhooks_trigger_token', 'agent_webhooks', ['trigger_token'], unique=True)


def downgrade() -> None:
    op.drop_index('idx_webhooks_trigger_token', table_name='agent_webhooks')
    op.drop_index('idx_webhooks_agent_id', table_name='agent_webhooks')
    op.drop_table('agent_webhooks')
