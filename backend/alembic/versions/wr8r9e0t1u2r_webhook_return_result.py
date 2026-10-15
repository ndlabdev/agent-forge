"""A webhook returns run answers to whoever calls its trigger URL only when
its owner says so (off by default).

Revision ID: wr8r9e0t1u2r
Revises: wq7d8r9o0p1k
Create Date: 2026-10-15

"""
import sqlalchemy as sa
from alembic import op

revision = "wr8r9e0t1u2r"
down_revision = "wq7d8r9o0p1k"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agent_webhooks", sa.Column("return_result", sa.Boolean(), nullable=False, server_default="false"))


def downgrade() -> None:
    op.drop_column("agent_webhooks", "return_result")
