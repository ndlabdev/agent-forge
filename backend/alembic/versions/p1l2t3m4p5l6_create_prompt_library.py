"""create prompt_templates + prompt_template_versions tables

Revision ID: p1l2t3m4p5l6
Revises: e1v2e3n4t5l6
Create Date: 2026-05-24
"""

from alembic import op
import sqlalchemy as sa


revision = "p1l2t3m4p5l6"
down_revision = "e1v2e3n4t5l6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "prompt_templates",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("org_id", sa.String(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("slug", sa.String(120), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category", sa.String(50), server_default="general", nullable=False),
        sa.Column("tags", sa.dialects.postgresql.JSONB(), server_default="[]", nullable=False),
        sa.Column("icon", sa.String(50), server_default="i-lucide-file-text", nullable=False),
        sa.Column("current_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("is_public", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("clone_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("use_count", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("published_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_index(
        "uq_prompts_user_name_personal", "prompt_templates", ["user_id", "name"],
        unique=True, postgresql_where="org_id IS NULL",
    )
    op.create_index(
        "uq_prompts_org_name", "prompt_templates", ["org_id", "name"],
        unique=True, postgresql_where="org_id IS NOT NULL",
    )
    op.create_index(
        "uq_prompts_slug", "prompt_templates", ["slug"],
        unique=True, postgresql_where="slug IS NOT NULL",
    )
    op.create_index(
        "ix_prompts_user_created", "prompt_templates", ["user_id", "created_at"],
        postgresql_where="is_active = true",
    )
    op.create_index(
        "ix_prompts_org_created", "prompt_templates", ["org_id", "created_at"],
        postgresql_where="org_id IS NOT NULL AND is_active = true",
    )
    op.create_index(
        "ix_prompts_public_created", "prompt_templates", ["created_at"],
        postgresql_where="is_public = true AND is_active = true",
    )
    op.create_index(
        "ix_prompts_public_category", "prompt_templates", ["category", "created_at"],
        postgresql_where="is_public = true AND is_active = true",
    )
    op.create_index(
        "gix_prompts_tags_public", "prompt_templates", ["tags"],
        postgresql_using="gin", postgresql_where="is_public = true",
    )

    op.create_table(
        "prompt_template_versions",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "template_id", sa.String(),
            sa.ForeignKey("prompt_templates.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("variables", sa.dialects.postgresql.JSONB(), server_default="[]", nullable=False),
        sa.Column("estimated_tokens", sa.Integer(), server_default="0", nullable=False),
        sa.Column("content_hash", sa.CHAR(64), nullable=False),
        sa.Column("changelog", sa.Text(), nullable=True),
        sa.Column(
            "created_by", sa.String(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_index(
        "uq_prompt_versions_template_version", "prompt_template_versions",
        ["template_id", "version"], unique=True,
    )
    op.create_index(
        "ix_prompt_versions_template_created", "prompt_template_versions",
        ["template_id", "created_at"],
    )
    op.create_index(
        "uq_prompt_versions_template_hash", "prompt_template_versions",
        ["template_id", "content_hash"], unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_prompt_versions_template_hash", table_name="prompt_template_versions")
    op.drop_index("ix_prompt_versions_template_created", table_name="prompt_template_versions")
    op.drop_index("uq_prompt_versions_template_version", table_name="prompt_template_versions")
    op.drop_table("prompt_template_versions")

    op.drop_index("gix_prompts_tags_public", table_name="prompt_templates")
    op.drop_index("ix_prompts_public_category", table_name="prompt_templates")
    op.drop_index("ix_prompts_public_created", table_name="prompt_templates")
    op.drop_index("ix_prompts_org_created", table_name="prompt_templates")
    op.drop_index("ix_prompts_user_created", table_name="prompt_templates")
    op.drop_index("uq_prompts_slug", table_name="prompt_templates")
    op.drop_index("uq_prompts_org_name", table_name="prompt_templates")
    op.drop_index("uq_prompts_user_name_personal", table_name="prompt_templates")
    op.drop_table("prompt_templates")
