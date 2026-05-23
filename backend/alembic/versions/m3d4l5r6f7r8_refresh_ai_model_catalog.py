"""Refresh AI model catalog to 2026-05 versions.

Replaces deprecated provider model IDs and remaps any agents / templates /
version snapshots that still reference them. Historical Run.model_used is
left intact for audit accuracy.

Replacements:
  claude-opus-4-6  -> claude-opus-4-7   (Anthropic flagship refresh)
  gpt-4.1-nano     -> gpt-5.4-nano      (OpenAI: 4.1 family being retired)
  gpt-4.1-mini     -> gpt-5.4-mini      (OpenAI: API 404 since 2026-02-16)
  o4-mini          -> gpt-5.1           (OpenAI: o4-mini retired, GPT-5.1 reasoning)

Revision ID: m3d4l5r6f7r8
Revises: c2r3e4d5i6t7
Create Date: 2026-05-12
"""
import uuid

from alembic import op
import sqlalchemy as sa


revision = "m3d4l5r6f7r8"
down_revision = "c2r3e4d5i6t7"
branch_labels = None
depends_on = None


_REPLACEMENTS = [
    {
        "old": "claude-opus-4-6",
        "new": {
            "model_id": "claude-opus-4-7",
            "display_name": "Claude Opus 4.7",
            "provider": "anthropic",
            "description": "Most intelligent Claude for complex reasoning and agentic coding",
            "input_price": 5.00,
            "output_price": 25.00,
            "credit_cost": 5,
            "is_free_tier": False,
            "context_window": 200000,
            "max_output_tokens": 128000,
            "supports_tools": True,
            "supports_vision": True,
            "supports_streaming": True,
            "icon": "i-lucide-sparkles",
            "color": "#c084fc",
            "sort_order": 3,
        },
    },
    {
        "old": "gpt-4.1-nano",
        "new": {
            "model_id": "gpt-5.4-nano",
            "display_name": "GPT-5.4 Nano",
            "provider": "openai",
            "description": "Ultra-fast and cheapest OpenAI model for simple tasks",
            "input_price": 0.20,
            "output_price": 1.25,
            "credit_cost": 1,
            "is_free_tier": True,
            "context_window": 1000000,
            "max_output_tokens": 32000,
            "supports_tools": True,
            "supports_vision": True,
            "supports_streaming": True,
            "icon": "i-lucide-zap",
            "color": "#f97316",
            "sort_order": 1,
        },
    },
    {
        "old": "gpt-4.1-mini",
        "new": {
            "model_id": "gpt-5.4-mini",
            "display_name": "GPT-5.4 Mini",
            "provider": "openai",
            "description": "Balanced OpenAI model with strong instruction following",
            "input_price": 0.75,
            "output_price": 4.50,
            "credit_cost": 3,
            "is_free_tier": False,
            "context_window": 1000000,
            "max_output_tokens": 32000,
            "supports_tools": True,
            "supports_vision": True,
            "supports_streaming": True,
            "icon": "i-lucide-brain",
            "color": "#fb923c",
            "sort_order": 2,
        },
    },
    {
        "old": "o4-mini",
        "new": {
            "model_id": "gpt-5.1",
            "display_name": "GPT-5.1 Reasoning",
            "provider": "openai",
            "description": "Advanced reasoning model for math, science, and coding",
            "input_price": 2.50,
            "output_price": 15.00,
            "credit_cost": 5,
            "is_free_tier": False,
            "context_window": 400000,
            "max_output_tokens": 100000,
            "supports_tools": True,
            "supports_vision": True,
            "supports_streaming": True,
            "icon": "i-lucide-sparkles",
            "color": "#f59e0b",
            "sort_order": 3,
        },
    },
]


def upgrade() -> None:
    bind = op.get_bind()

    ai_models = sa.table(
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

    # 1. Insert new models (if not already present from a prior partial run).
    for r in _REPLACEMENTS:
        new = r["new"]
        exists = bind.execute(
            sa.text("SELECT 1 FROM ai_models WHERE model_id = :mid"),
            {"mid": new["model_id"]},
        ).scalar()
        if not exists:
            op.bulk_insert(ai_models, [{"id": str(uuid.uuid4()), **new}])

    # 2. Remap agent / template / version references from old -> new model_id.
    for r in _REPLACEMENTS:
        for table in ("agents", "agent_versions", "agent_templates"):
            bind.execute(
                sa.text(
                    f"UPDATE {table} SET model_preference = :new "  # noqa: S608 (table literal)
                    "WHERE model_preference = :old"
                ),
                {"new": r["new"]["model_id"], "old": r["old"]},
            )

    # 3. Deactivate old rows (keep them so historical Run.model_used renders).
    for r in _REPLACEMENTS:
        bind.execute(
            sa.text("UPDATE ai_models SET is_active = false WHERE model_id = :mid"),
            {"mid": r["old"]},
        )


def downgrade() -> None:
    bind = op.get_bind()

    # Reactivate old rows
    for r in _REPLACEMENTS:
        bind.execute(
            sa.text("UPDATE ai_models SET is_active = true WHERE model_id = :mid"),
            {"mid": r["old"]},
        )

    # Reverse the agent remap
    for r in _REPLACEMENTS:
        for table in ("agents", "agent_versions", "agent_templates"):
            bind.execute(
                sa.text(
                    f"UPDATE {table} SET model_preference = :old "  # noqa: S608
                    "WHERE model_preference = :new"
                ),
                {"new": r["new"]["model_id"], "old": r["old"]},
            )

    # Remove newly-inserted rows
    for r in _REPLACEMENTS:
        bind.execute(
            sa.text("DELETE FROM ai_models WHERE model_id = :mid"),
            {"mid": r["new"]["model_id"]},
        )
