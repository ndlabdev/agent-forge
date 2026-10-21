"""Prompt Library: the Gallery's categories, and Lucide icons only (docs/PROMPT_LIBRARY_PLAN.md PL1, §8.7).

Old free-text categories are mapped: development → engineering; writing,
marketing → content; productivity, communication → operations; the
Gallery's own stay; anything else → other.

Revision ID: pl1c2a3t4e5g
Revises: pl0r2e3l4e5a
Create Date: 2026-10-21

"""
import sqlalchemy as sa
from alembic import op

revision = "pl1c2a3t4e5g"
down_revision = "pl0r2e3l4e5a"
branch_labels = None
depends_on = None

KEPT = ("support", "research", "sales", "operations", "engineering", "content", "data", "other")
MAPPED = {"development": "engineering", "writing": "content", "marketing": "content",
          "productivity": "operations", "communication": "operations"}


def upgrade() -> None:
    for old, new in MAPPED.items():
        op.execute(sa.text("UPDATE prompt_templates SET category = :new WHERE category = :old")
                   .bindparams(new=new, old=old))
    op.execute(sa.text("UPDATE prompt_templates SET category = 'other' WHERE category NOT IN :kept")
               .bindparams(sa.bindparam("kept", value=KEPT, expanding=True)))
    op.execute("UPDATE prompt_templates SET icon = 'i-lucide-file-text' "
               "WHERE icon !~ '^i-lucide-[a-z0-9]+(-[a-z0-9]+)*$'")
    op.alter_column("prompt_templates", "category", server_default="other")


def downgrade() -> None:
    # The old free text isn't kept; only the default goes back.
    op.alter_column("prompt_templates", "category", server_default="general")
