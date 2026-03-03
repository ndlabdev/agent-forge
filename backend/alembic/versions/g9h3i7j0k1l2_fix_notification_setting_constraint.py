"""Fix notification_settings: replace unique(agent_id) with unique(agent_id, user_id)

Revision ID: g9h3i7j0k1l2
Revises: f8g2h6i9j0k1
Create Date: 2026-03-04

"""
from alembic import op

revision: str = 'g9h3i7j0k1l2'
down_revision: str = 'f8g2h6i9j0k1'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Drop the old unique constraint on agent_id alone
    op.drop_constraint(
        'notification_settings_agent_id_key', 'notification_settings', type_='unique'
    )
    # Add composite unique constraint on (agent_id, user_id)
    op.create_unique_constraint(
        'uq_notification_settings_agent_user', 'notification_settings', ['agent_id', 'user_id']
    )


def downgrade() -> None:
    op.drop_constraint(
        'uq_notification_settings_agent_user', 'notification_settings', type_='unique'
    )
    op.create_unique_constraint(
        'notification_settings_agent_id_key', 'notification_settings', ['agent_id']
    )
