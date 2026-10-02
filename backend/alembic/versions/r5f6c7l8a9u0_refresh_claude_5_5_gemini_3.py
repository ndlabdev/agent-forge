"""Refresh model catalog to the current Claude 5.5 and Gemini 3.x generation.

  claude-sonnet-4-6 -> claude-sonnet-5-5      ($3/$15 -> $2/$10, credit_cost 3)
  claude-opus-4-8   -> claude-opus-5-5        ($5/$25 -> $4/$20, credit_cost 5)
  gemini-2.5-flash  -> gemini-3.5-flash-lite  (same $0.30/$2.50, free tier, credit_cost 1)
  gemini-2.5-pro    -> gemini-3.8-flash       ($1.25/$10 -> $0.75/$3.75, credit_cost 3)

Claude Haiku 4.5 is still the current Haiku and is untouched. OpenAI is not
changed here: the GPT-6 family only supports tool calling through the
Responses API, which the OpenAI adapter does not use yet.

For each pair: insert the new model, remap agents / agent versions /
templates and *active* (draft/running) A/B test variants that still point at
the old ID, then deactivate the old row (kept so historical Run.model_used
still renders). Credit costs keep their tier so routing (credit_cost 3 =
"balanced") and user billing are unchanged.

Pricing notes:
- Opus 5.5 cache reads are $0.20/1M (0.05x input, below the 0.1x provider
  default), so cache_read_price is set explicitly. Sonnet 5.5 is $0.20 too.
- Gemini 3.8 Flash is $0.75/$3.75 through 2026-12-31 and $1.50/$7.50 from
  2027-01-01 — update input/output/cache prices on that date.

Revision ID: r5f6c7l8a9u0
Revises: c4c8e2p1r5c6
Create Date: 2026-10-02
"""
import uuid

from alembic import op
import sqlalchemy as sa


revision = "r5f6c7l8a9u0"
down_revision = "c4c8e2p1r5c6"
branch_labels = None
depends_on = None


_COMMON = {
    "is_free_tier": False,
    "supports_tools": True,
    "supports_vision": True,
    "supports_streaming": True,
}

# (old model_id, new row)
_REPLACEMENTS: list[tuple[str, dict]] = [
    ("claude-sonnet-4-6", {
        **_COMMON,
        "model_id": "claude-sonnet-5-5",
        "display_name": "Claude Sonnet 5.5",
        "provider": "anthropic",
        "description": "Best balance of speed and intelligence for everyday coding, agent and enterprise work",
        "input_price": 2.00,
        "output_price": 10.00,
        "cache_read_price": 0.20,
        "credit_cost": 3,
        "context_window": 1000000,
        "max_output_tokens": 128000,
        "icon": "i-lucide-brain",
        "color": "#60a5fa",
        "sort_order": 2,
    }),
    ("claude-opus-4-8", {
        **_COMMON,
        "model_id": "claude-opus-5-5",
        "display_name": "Claude Opus 5.5",
        "provider": "anthropic",
        "description": "Most capable Opus — frontier reasoning, coding and long-horizon agentic work",
        "input_price": 4.00,
        "output_price": 20.00,
        "cache_read_price": 0.20,
        "credit_cost": 5,
        "context_window": 1000000,
        "max_output_tokens": 128000,
        "icon": "i-lucide-sparkles",
        "color": "#c084fc",
        "sort_order": 3,
    }),
    ("gemini-2.5-flash", {
        **_COMMON,
        "model_id": "gemini-3.5-flash-lite",
        "display_name": "Gemini 3.5 Flash-Lite",
        "provider": "google",
        "description": "Fast and free Google model for high-volume tasks",
        "input_price": 0.30,
        "output_price": 2.50,
        "cache_read_price": 0.03,
        "credit_cost": 1,
        "is_free_tier": True,
        "context_window": 1048576,
        "max_output_tokens": 65536,
        "icon": "i-lucide-zap",
        "color": "#38bdf8",
        "sort_order": 1,
    }),
    ("gemini-2.5-pro", {
        **_COMMON,
        "model_id": "gemini-3.8-flash",
        "display_name": "Gemini 3.8 Flash",
        "provider": "google",
        "description": "Latest Google model for agents, coding and complex multi-step work",
        "input_price": 0.75,
        "output_price": 3.75,
        "cache_read_price": 0.075,
        "credit_cost": 3,
        "context_window": 1048576,
        "max_output_tokens": 65536,
        "icon": "i-lucide-brain",
        "color": "#2dd4bf",
        "sort_order": 2,
    }),
]

# Tables whose model reference should follow the replacement. ab_test_variants
# is limited to tests that haven't run to completion — finished tests keep
# their original model as a historical record.
_REMAP_SQL = [
    "UPDATE agents SET model_preference = :new WHERE model_preference = :old",
    "UPDATE agent_versions SET model_preference = :new WHERE model_preference = :old",
    "UPDATE agent_templates SET model_preference = :new WHERE model_preference = :old",
    (
        "UPDATE ab_test_variants SET model = :new WHERE model = :old "
        "AND test_id IN (SELECT id FROM ab_tests WHERE status IN ('draft', 'running'))"
    ),
]

_ai_models = sa.table(
    "ai_models",
    sa.column("id", sa.String),
    sa.column("model_id", sa.String),
    sa.column("display_name", sa.String),
    sa.column("provider", sa.String),
    sa.column("description", sa.Text),
    sa.column("input_price", sa.DECIMAL),
    sa.column("output_price", sa.DECIMAL),
    sa.column("cache_read_price", sa.DECIMAL),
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
    sa.column("needs_pricing", sa.Boolean),
    sa.column("sort_order", sa.Integer),
)


def upgrade() -> None:
    bind = op.get_bind()
    for old, new in _REPLACEMENTS:
        new_id = new["model_id"]
        exists = bind.execute(
            sa.text("SELECT 1 FROM ai_models WHERE model_id = :mid"), {"mid": new_id}
        ).scalar()
        if exists:
            # A weekly catalog poll may have inserted a priced-zero placeholder
            # for this ID — overwrite it with the real config and activate it.
            bind.execute(
                _ai_models.update()
                .where(_ai_models.c.model_id == new_id)
                .values(**new, is_active=True, needs_pricing=False)
            )
        else:
            op.bulk_insert(
                _ai_models,
                [{"id": str(uuid.uuid4()), **new, "is_active": True, "needs_pricing": False}],
            )

        for sql in _REMAP_SQL:
            bind.execute(sa.text(sql), {"new": new_id, "old": old})

        bind.execute(
            sa.text("UPDATE ai_models SET is_active = false WHERE model_id = :mid"), {"mid": old}
        )


def downgrade() -> None:
    bind = op.get_bind()
    for old, new in _REPLACEMENTS:
        new_id = new["model_id"]
        bind.execute(
            sa.text("UPDATE ai_models SET is_active = true WHERE model_id = :mid"), {"mid": old}
        )
        for sql in _REMAP_SQL:
            bind.execute(sa.text(sql), {"new": old, "old": new_id})
        bind.execute(sa.text("DELETE FROM ai_models WHERE model_id = :mid"), {"mid": new_id})
