"""deep_research tool: agents commission a Deep Research report mid-task.

Adds the tool's catalog row (the LLM-facing description and schema come
from the tools table).

Revision ID: t0o1l2r3s4h5
Revises: d5r6e7s8e9a0
Create Date: 2026-10-04
"""
import json
import uuid

from alembic import op
import sqlalchemy as sa


revision = "t0o1l2r3s4h5"
down_revision = "d5r6e7s8e9a0"
branch_labels = None
depends_on = None

_DESCRIPTION = "Commission a Deep Research report: searches the web (and this agent's knowledge bases), reads many sources and returns a cited summary. Slow (1-5+ minutes) and costly — use only for questions that need several up-to-date sources, not for facts you can answer directly. Cite the returned sources as [S#] in your answer."
_SCHEMA = {
    "type": "object",
    "properties": {
        "question": {
            "type": "string",
            "maxLength": 2000,
            "description": "The research question, specific and self-contained (who, what, where, when)."
        },
        "depth": {
            "type": "string",
            "enum": [
                "quick",
                "standard",
                "deep"
            ],
            "description": "quick (default, ~1 min) · standard (gap-filling round) · deep (most thorough)."
        }
    },
    "required": [
        "question"
    ]
}


def upgrade() -> None:
    op.get_bind().execute(
        sa.text(
            "INSERT INTO tools (id, name, display_name, description, input_schema, category, sort_order, is_active, config) "
            "VALUES (:id, 'deep_research', 'Deep Research', :d, CAST(:s AS jsonb), 'web', 4, true, '{}'::jsonb) "
            "ON CONFLICT (name) DO NOTHING"
        ),
        {"id": str(uuid.uuid4()), "d": _DESCRIPTION, "s": json.dumps(_SCHEMA)},
    )


def downgrade() -> None:
    op.execute("DELETE FROM tools WHERE name = 'deep_research'")
