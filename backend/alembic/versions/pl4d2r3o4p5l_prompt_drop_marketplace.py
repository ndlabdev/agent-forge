"""Prompt Library: drop what the old public prompt marketplace left (docs/PROMPT_LIBRARY_PLAN.md Q6).

slug, is_public, clone_count, published_at and use_count go with their
indexes. A prompt's usage is now counted from runs (runs.prompt_template_id).
The data in them is lost (decided: Q6).

Every version's content_hash is computed again the way services/prompt_render
does now (text + variables, None values and type "text" left out), so an
unchanged text is recognized whenever it was saved.

Revision ID: pl4d2r3o4p5l
Revises: pl1c2a3t4e5g
Create Date: 2026-10-21

"""
import hashlib
import json

import sqlalchemy as sa
from alembic import op

revision = "pl4d2r3o4p5l"
down_revision = "pl1c2a3t4e5g"
branch_labels = None
depends_on = None

INDEXES = ("uq_prompts_slug", "ix_prompts_public_created", "ix_prompts_public_category", "gix_prompts_tags_public")
COLUMNS = ("slug", "is_public", "clone_count", "use_count", "published_at")


def _hash(content: str, variables: list | None) -> str:
    # As app/services/prompt_render.content_hash (kept here: a migration doesn't change).
    norm = [{k: v for k, v in var.items() if v is not None and not (k == "type" and v == "text")}
            for var in variables or []]
    payload = content if not norm else content + "\x00" + json.dumps(
        norm, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def upgrade() -> None:
    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, content, variables FROM prompt_template_versions")).all()
    for row in rows:
        conn.execute(sa.text("UPDATE prompt_template_versions SET content_hash = :h WHERE id = :id"),
                     {"h": _hash(row.content, row.variables), "id": row.id})
    for name in INDEXES:
        op.execute(f"DROP INDEX IF EXISTS {name}")
    for name in COLUMNS:
        op.drop_column("prompt_templates", name)


def downgrade() -> None:
    op.add_column("prompt_templates", sa.Column("slug", sa.String(120), nullable=True))
    op.add_column("prompt_templates", sa.Column("is_public", sa.Boolean(), nullable=False, server_default="false"))
    op.add_column("prompt_templates", sa.Column("clone_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("prompt_templates", sa.Column("use_count", sa.BigInteger(), nullable=False, server_default="0"))
    op.add_column("prompt_templates", sa.Column("published_at", sa.TIMESTAMP(timezone=True), nullable=True))
    op.create_index("uq_prompts_slug", "prompt_templates", ["slug"], unique=True,
                    postgresql_where=sa.text("slug IS NOT NULL"))
    op.create_index("ix_prompts_public_created", "prompt_templates", ["created_at"],
                    postgresql_where=sa.text("is_public = true AND is_active = true"))
    op.create_index("ix_prompts_public_category", "prompt_templates", ["category", "created_at"],
                    postgresql_where=sa.text("is_public = true AND is_active = true"))
    op.create_index("gix_prompts_tags_public", "prompt_templates", ["tags"], postgresql_using="gin",
                    postgresql_where=sa.text("is_public = true"))
