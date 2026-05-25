"""link agents to prompt_templates (prompt_template_id + prompt_version_pinned)

Revision ID: p2l3a4g5e6n7
Revises: p1l2t3m4p5l6
Create Date: 2026-05-24
"""

from alembic import op
import sqlalchemy as sa


revision = "p2l3a4g5e6n7"
down_revision = "p1l2t3m4p5l6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "agents",
        sa.Column("prompt_template_id", sa.String(), nullable=True),
    )
    op.add_column(
        "agents",
        sa.Column("prompt_version_pinned", sa.Integer(), nullable=True),
    )
    op.add_column(
        "agents",
        sa.Column("prompt_template_values", sa.dialects.postgresql.JSONB(), nullable=True),
    )
    op.create_foreign_key(
        "fk_agents_prompt_template",
        "agents", "prompt_templates",
        ["prompt_template_id"], ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_agents_prompt_template", "agents",
        ["prompt_template_id"],
        postgresql_where="prompt_template_id IS NOT NULL",
    )


def downgrade() -> None:
    op.drop_index("ix_agents_prompt_template", table_name="agents")
    op.drop_constraint("fk_agents_prompt_template", "agents", type_="foreignkey")
    op.drop_column("agents", "prompt_template_values")
    op.drop_column("agents", "prompt_version_pinned")
    op.drop_column("agents", "prompt_template_id")
