"""A version keeps more of the agent: answer format, collaboration, prompt link.

`settings` holds the fields added after versions were first kept. NULL means
the version was saved before this — it says nothing about them, and restoring
it leaves them as they are.

Revision ID: wd4v5e6r7s8n
Revises: wc3s4t5e6p7s
Create Date: 2026-10-13
"""
from alembic import op


revision = "wd4v5e6r7s8n"
down_revision = "wc3s4t5e6p7s"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE agent_versions ADD COLUMN IF NOT EXISTS settings JSONB")


def downgrade() -> None:
    op.drop_column("agent_versions", "settings")
