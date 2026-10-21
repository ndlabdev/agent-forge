"""Prompt Library: drafts and releases, runs record their prompt (docs/PROMPT_LIBRARY_PLAN.md PL0).

- prompt_template_versions.status: every existing version was live once, so "released".
- The unique (template_id, content_hash) goes: going back to an earlier text is
  a release of that version, and the hash now covers the variables too.
- runs.prompt_template_id / prompt_version: which prompt version a run used.

Revision ID: pl0r2e3l4e5a
Revises: mk4r2e3v4i5e
Create Date: 2026-10-21

"""
import sqlalchemy as sa
from alembic import op

revision = "pl0r2e3l4e5a"
down_revision = "mk4r2e3v4i5e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("prompt_template_versions",
                  sa.Column("status", sa.String(20), nullable=False, server_default="released"))
    op.drop_index("uq_prompt_versions_template_hash", table_name="prompt_template_versions")
    op.create_index("ix_prompt_versions_template_hash", "prompt_template_versions",
                    ["template_id", "content_hash"])

    op.add_column("runs", sa.Column("prompt_template_id", sa.String(),
                                    sa.ForeignKey("prompt_templates.id", ondelete="SET NULL"), nullable=True))
    op.add_column("runs", sa.Column("prompt_version", sa.Integer(), nullable=True))
    op.create_index("idx_runs_prompt", "runs", ["prompt_template_id", "created_at"],
                    postgresql_where=sa.text("prompt_template_id IS NOT NULL"))


def downgrade() -> None:
    op.drop_index("idx_runs_prompt", table_name="runs")
    op.drop_column("runs", "prompt_version")
    op.drop_column("runs", "prompt_template_id")
    op.drop_index("ix_prompt_versions_template_hash", table_name="prompt_template_versions")
    # Drafts may repeat a text; only released ones can be made unique again.
    op.execute("DELETE FROM prompt_template_versions WHERE status = 'draft'")
    op.create_index("uq_prompt_versions_template_hash", "prompt_template_versions",
                    ["template_id", "content_hash"], unique=True)
    op.drop_column("prompt_template_versions", "status")
