"""Refresh Anthropic flagship to Claude Opus 4.8.

  claude-opus-4-7  -> claude-opus-4-8   (Anthropic flagship refresh)

Inserts the new model, remaps any agents / templates / version snapshots that
still point at 4.7, and deactivates the old row (kept so historical
Run.model_used still renders). Same price tier as 4.7 ($5 / $25 per 1M,
credit_cost 5), so no billing impact. Sonnet 4.6 and Haiku 4.5 are already
current and untouched.

Revision ID: p2u3s4o5p6q7
Revises: o1r2g3t4i5e6
Create Date: 2026-06-09
"""
import uuid

from alembic import op
import sqlalchemy as sa


revision = "p2u3s4o5p6q7"
down_revision = "o1r2g3t4i5e6"
branch_labels = None
depends_on = None


_OLD = "claude-opus-4-7"
_NEW = {
    "model_id": "claude-opus-4-8",
    "display_name": "Claude Opus 4.8",
    "provider": "anthropic",
    "description": "Most capable Claude — state-of-the-art agentic, long-horizon, and knowledge work",
    "input_price": 5.00,
    "output_price": 25.00,
    "credit_cost": 5,
    "is_free_tier": False,
    "context_window": 1000000,
    "max_output_tokens": 128000,
    "supports_tools": True,
    "supports_vision": True,
    "supports_streaming": True,
    "icon": "i-lucide-sparkles",
    "color": "#c084fc",
    "sort_order": 3,
}

_ai_models = sa.table(
    "ai_models",
    sa.column("id", sa.String),
    sa.column("model_id", sa.String),
    sa.column("display_name", sa.String),
    sa.column("provider", sa.String),
    sa.column("description", sa.Text),
    sa.column("input_price", sa.DECIMAL),
    sa.column("output_price", sa.DECIMAL),
    sa.column("credit_cost", sa.Integer),
    sa.column("is_free_tier", sa.Boolean),
    sa.column("context_window", sa.Integer),
    sa.column("max_output_tokens", sa.Integer),
    sa.column("supports_tools", sa.Boolean),
    sa.column("supports_vision", sa.Boolean),
    sa.column("supports_streaming", sa.Boolean),
    sa.column("icon", sa.String),
    sa.column("color", sa.String),
    sa.column("is_active", sa.Boolean),
    sa.column("sort_order", sa.Integer),
)


def upgrade() -> None:
    bind = op.get_bind()

    # 1. Insert the new flagship if not already present.
    exists = bind.execute(
        sa.text("SELECT 1 FROM ai_models WHERE model_id = :mid"), {"mid": _NEW["model_id"]}
    ).scalar()
    if not exists:
        op.bulk_insert(_ai_models, [{"id": str(uuid.uuid4()), **_NEW}])

    # 2. Remap agent / template / version references 4.7 -> 4.8.
    for table in ("agents", "agent_versions", "agent_templates"):
        bind.execute(
            sa.text(
                f"UPDATE {table} SET model_preference = :new "  # noqa: S608
                "WHERE model_preference = :old"
            ),
            {"new": _NEW["model_id"], "old": _OLD},
        )

    # 3. Deactivate the old row (kept for historical Run.model_used rendering).
    bind.execute(
        sa.text("UPDATE ai_models SET is_active = false WHERE model_id = :mid"), {"mid": _OLD}
    )


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        sa.text("UPDATE ai_models SET is_active = true WHERE model_id = :mid"), {"mid": _OLD}
    )
    for table in ("agents", "agent_versions", "agent_templates"):
        bind.execute(
            sa.text(
                f"UPDATE {table} SET model_preference = :old "  # noqa: S608
                "WHERE model_preference = :new"
            ),
            {"new": _NEW["model_id"], "old": _OLD},
        )
    bind.execute(sa.text("DELETE FROM ai_models WHERE model_id = :mid"), {"mid": _NEW["model_id"]})
