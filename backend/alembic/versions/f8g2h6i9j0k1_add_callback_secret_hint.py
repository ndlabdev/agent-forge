"""Add callback_secret_hint to agent_webhooks

Revision ID: f8g2h6i9j0k1
Revises: e7f1g5h8i9j0
Create Date: 2026-03-03

"""
from alembic import op
import sqlalchemy as sa

revision: str = 'f8g2h6i9j0k1'
down_revision: str = 'e7f1g5h8i9j0'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'agent_webhooks',
        sa.Column('callback_secret_hint', sa.String(20), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('agent_webhooks', 'callback_secret_hint')
