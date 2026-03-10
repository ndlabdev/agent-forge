"""add active_org_id to users

Revision ID: q9r3s7t0u1v2
Revises: 59f0f15444ca
Create Date: 2026-03-10 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'q9r3s7t0u1v2'
down_revision: Union[str, None] = '59f0f15444ca'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'users',
        sa.Column('active_org_id', sa.String(), nullable=True),
    )
    op.create_foreign_key(
        'fk_users_active_org_id',
        'users',
        'organizations',
        ['active_org_id'],
        ['id'],
        ondelete='SET NULL',
    )
    op.create_index('ix_users_active_org_id', 'users', ['active_org_id'])

    # Backfill: set active_org_id for users who are already in an org (as owner)
    op.execute("""
        UPDATE users
        SET active_org_id = org_members.org_id
        FROM org_members
        JOIN organizations ON organizations.id = org_members.org_id
        WHERE org_members.user_id = users.id
          AND org_members.role = 'owner'
          AND organizations.is_active = true
    """)

    # Backfill: set active_org_id for members too
    op.execute("""
        UPDATE users
        SET active_org_id = org_members.org_id
        FROM org_members
        JOIN organizations ON organizations.id = org_members.org_id
        WHERE org_members.user_id = users.id
          AND users.active_org_id IS NULL
          AND organizations.is_active = true
    """)


def downgrade() -> None:
    op.drop_index('ix_users_active_org_id', table_name='users')
    op.drop_constraint('fk_users_active_org_id', 'users', type_='foreignkey')
    op.drop_column('users', 'active_org_id')
