"""Find the batch items that are under way without reading every item.

The batch sweep looks, every minute, for running items whose run has ended.
A partial index keeps that lookup the size of what is running, not of every
item ever made.

Revision ID: wb2r3u4n5n6g
Revises: wa1b2a3t4c5h
Create Date: 2026-10-12
"""
from alembic import op
import sqlalchemy as sa


revision = "wb2r3u4n5n6g"
down_revision = "wa1b2a3t4c5h"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("idx_batch_items_running", "batch_run_items", ["run_id"],
                    postgresql_where=sa.text("status = 'running'"), if_not_exists=True)


def downgrade() -> None:
    op.drop_index("idx_batch_items_running", table_name="batch_run_items", if_exists=True)
