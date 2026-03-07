"""add agent_templates category+name index

Revision ID: p8q2r6s9t0u1
Revises: o7p1q5r8s9t0
Create Date: 2026-03-07

"""
from alembic import op

revision = "p8q2r6s9t0u1"
down_revision = "o7p1q5r8s9t0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_agent_templates_category_name", "agent_templates", ["category", "name"])


def downgrade() -> None:
    op.drop_index("ix_agent_templates_category_name", table_name="agent_templates")
