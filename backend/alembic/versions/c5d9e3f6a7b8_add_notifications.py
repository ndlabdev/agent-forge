"""Add notification_settings and notifications tables

Revision ID: c5d9e3f6a7b8
Revises: b4c8d2e3f5a6
Create Date: 2026-03-02

"""
from alembic import op
import sqlalchemy as sa

revision: str = 'c5d9e3f6a7b8'
down_revision: str = 'b4c8d2e3f5a6'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'notification_settings',
        sa.Column('id', sa.String(), primary_key=True),
        sa.Column('agent_id', sa.String(), sa.ForeignKey('agents.id', ondelete='CASCADE'), nullable=False, unique=True),
        sa.Column('user_id', sa.String(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('on_success', sa.Boolean(), server_default=sa.text('true')),
        sa.Column('on_failure', sa.Boolean(), server_default=sa.text('true')),
        sa.Column('on_timeout', sa.Boolean(), server_default=sa.text('true')),
        sa.Column('channel_in_app', sa.Boolean(), server_default=sa.text('true')),
        sa.Column('channel_email', sa.Boolean(), server_default=sa.text('false')),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        'notifications',
        sa.Column('id', sa.String(), primary_key=True),
        sa.Column('user_id', sa.String(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('agent_id', sa.String(), sa.ForeignKey('agents.id', ondelete='SET NULL'), nullable=True),
        sa.Column('run_id', sa.String(), sa.ForeignKey('runs.id', ondelete='SET NULL'), nullable=True),
        sa.Column('event', sa.String(50), nullable=False),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('is_read', sa.Boolean(), server_default=sa.text('false')),
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )

    op.create_index(
        'idx_notifications_user_unread', 'notifications', ['user_id', 'created_at'],
        postgresql_where=sa.text('is_read = false'),
    )
    op.create_index(
        'idx_notifications_user_created', 'notifications', ['user_id', 'created_at'],
    )


def downgrade() -> None:
    op.drop_index('idx_notifications_user_created', table_name='notifications')
    op.drop_index('idx_notifications_user_unread', table_name='notifications')
    op.drop_table('notifications')
    op.drop_table('notification_settings')
