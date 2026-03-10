"""add cascade delete to run and workflow_run user_id

Revision ID: 59f0f15444ca
Revises: p8q2r6s9t0u1
Create Date: 2026-03-10 04:10:00.962046

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '59f0f15444ca'
down_revision: Union[str, Sequence[str], None] = 'p8q2r6s9t0u1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # runs.user_id: add ON DELETE CASCADE
    op.drop_constraint("runs_user_id_fkey", "runs", type_="foreignkey")
    op.create_foreign_key("runs_user_id_fkey", "runs", "users", ["user_id"], ["id"], ondelete="CASCADE")

    # workflow_runs.user_id: add ON DELETE CASCADE
    op.drop_constraint("workflow_runs_user_id_fkey", "workflow_runs", type_="foreignkey")
    op.create_foreign_key("workflow_runs_user_id_fkey", "workflow_runs", "users", ["user_id"], ["id"], ondelete="CASCADE")


def downgrade() -> None:
    # Revert workflow_runs.user_id
    op.drop_constraint("workflow_runs_user_id_fkey", "workflow_runs", type_="foreignkey")
    op.create_foreign_key("workflow_runs_user_id_fkey", "workflow_runs", "users", ["user_id"], ["id"])

    # Revert runs.user_id
    op.drop_constraint("runs_user_id_fkey", "runs", type_="foreignkey")
    op.create_foreign_key("runs_user_id_fkey", "runs", "users", ["user_id"], ["id"])
