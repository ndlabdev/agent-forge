"""Where a cloned agent came from (docs/MARKETPLACE_PLAN.md MK0): who may review
a public agent — people who used a clone of it — and, later, its updates.

Revision ID: mk0a1s2r3c4e
Revises: ou4s5a6g7e8i
Create Date: 2026-10-20

"""
import sqlalchemy as sa
from alembic import op

revision = "mk0a1s2r3c4e"
down_revision = "ou4s5a6g7e8i"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agents", sa.Column("source_agent_id", sa.String(), nullable=True))
    op.create_foreign_key("fk_agents_source_agent", "agents", "agents", ["source_agent_id"], ["id"],
                          ondelete="SET NULL")
    op.create_index("idx_agents_source", "agents", ["source_agent_id"], if_not_exists=True,
                    postgresql_where=sa.text("source_agent_id IS NOT NULL"))


def downgrade() -> None:
    op.drop_index("idx_agents_source", table_name="agents", if_exists=True)
    op.drop_constraint("fk_agents_source_agent", "agents", type_="foreignkey")
    op.drop_column("agents", "source_agent_id")
