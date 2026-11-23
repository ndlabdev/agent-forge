"""Model lineup, November 2026: the newest models that work with the adapters.

Checked against the providers' price pages on 2026-11-23 and called live
through the adapters (GPT-6 Luna / Terra answered with a tool call; Gemini 4
answered 429/503 on the dev key — the IDs exist; Claude: dev key out of credit).

  claude-haiku-4-5-20251001 -> claude-haiku-5-5   ($1/$5 -> $0.10/$0.50; $0.50/$2.50 over 100K input)
  gpt-5.4-nano              -> gpt-6-luna         ($0.20/$1.25 -> $0.10/$0.50; 2x / 1.5x over 272K)
  gpt-5.4-mini, gpt-5.1     -> gpt-6.1-terra      ($1/$5, 3 credits; GPT-5.1 was 5)
  gemini-3.8-flash          -> gemini-4-hydrogen  ($1.50/$7.50 — what 3.8 Flash costs from 2027-01-01)
  new: gemini-4-carbon  $4/$20 (its price from 2026-12-01), 5 credits
  new: claude-fable-5-2 $8/$40, 12 credits, Business only (min_tier)

GPT-6.2 Sol / Astra are left out: with tools they need the Responses API
(/v1/chat/completions refuses tools unless reasoning is off, and these two
can't turn it off).

Adds ai_models.long_context_threshold / long_input_price / long_output_price
(a call over the threshold is priced at the long prices) and min_tier.

As before (r5f6c7l8a9u0): insert the new model, point agents, agent versions
and templates at it, deactivate the old row (kept so Run.model_used renders).

Revision ID: ml1n2u3p4n5
Revises: pz1m2o3d4e5
Create Date: 2026-11-23
"""
import uuid

import sqlalchemy as sa
from alembic import op

revision = "ml1n2u3p4n5"
down_revision = "pz1m2o3d4e5"
branch_labels = None
depends_on = None

_COMMON = {"supports_tools": True, "supports_vision": True, "supports_streaming": True,
           "is_free_tier": False, "long_context_threshold": None, "long_input_price": None,
           "long_output_price": None, "min_tier": None, "cache_write_price": None}

_NEW: list[dict] = [
    {**_COMMON, "model_id": "claude-haiku-5-5", "display_name": "Claude Haiku 5.5", "provider": "anthropic",
     "description": "Fast, low-cost Claude for high-volume work — routing, extraction, everyday agents",
     "input_price": 0.10, "output_price": 0.50, "cache_read_price": 0.01, "cache_write_price": 0.125,
     "long_context_threshold": 100000, "long_input_price": 0.50, "long_output_price": 2.50,
     "credit_cost": 1, "is_free_tier": True, "context_window": 1000000, "max_output_tokens": 128000,
     "icon": "i-lucide-zap", "color": "#f59e0b", "sort_order": 1},
    {**_COMMON, "model_id": "claude-fable-5-2", "display_name": "Claude Fable 5.2", "provider": "anthropic",
     "description": "Anthropic's most capable model — the hardest reasoning and long-horizon agent work",
     "input_price": 8.00, "output_price": 40.00, "cache_read_price": 0.20, "cache_write_price": 10.00,
     "credit_cost": 12, "min_tier": "business", "context_window": 1000000, "max_output_tokens": 128000,
     "icon": "i-lucide-crown", "color": "#f472b6", "sort_order": 4},
    {**_COMMON, "model_id": "gpt-6-luna", "display_name": "GPT-6 Luna", "provider": "openai",
     "description": "OpenAI's low-cost model for high-volume work",
     "input_price": 0.10, "output_price": 0.50, "cache_read_price": 0.01,
     "long_context_threshold": 272000, "long_input_price": 0.20, "long_output_price": 0.75,
     "credit_cost": 1, "is_free_tier": True, "context_window": 1050000, "max_output_tokens": 128000,
     "icon": "i-lucide-zap", "color": "#34d399", "sort_order": 1},
    {**_COMMON, "model_id": "gpt-6.1-terra", "display_name": "GPT-6.1 Terra", "provider": "openai",
     "description": "Fast, capable OpenAI model for agents and everyday work",
     "input_price": 1.00, "output_price": 5.00, "cache_read_price": 0.05,
     "long_context_threshold": 272000, "long_input_price": 2.00, "long_output_price": 7.50,
     "credit_cost": 3, "context_window": 1050000, "max_output_tokens": 128000,
     "icon": "i-lucide-brain", "color": "#10b981", "sort_order": 2},
    {**_COMMON, "model_id": "gemini-4-hydrogen", "display_name": "Gemini 4 Hydrogen", "provider": "google",
     "description": "Google's everyday Gemini 4 model for agents, coding and multi-step work",
     "input_price": 1.50, "output_price": 7.50, "cache_read_price": 0.075,
     "credit_cost": 3, "context_window": 1048576, "max_output_tokens": 65536,
     "icon": "i-lucide-brain", "color": "#2dd4bf", "sort_order": 2},
    {**_COMMON, "model_id": "gemini-4-carbon", "display_name": "Gemini 4 Carbon", "provider": "google",
     "description": "Google's most capable model — deep reasoning and long, complex work",
     "input_price": 4.00, "output_price": 20.00, "cache_read_price": 0.20,
     "credit_cost": 5, "context_window": 1048576, "max_output_tokens": 65536,
     "icon": "i-lucide-sparkles", "color": "#818cf8", "sort_order": 3},
]

# old → new; the old row is deactivated.
_REPLACED = {
    "claude-haiku-4-5-20251001": "claude-haiku-5-5",
    "gpt-5.4-nano": "gpt-6-luna",
    "gpt-5.4-mini": "gpt-6.1-terra",
    "gpt-5.1": "gpt-6.1-terra",
    "gemini-3.8-flash": "gemini-4-hydrogen",
}

_REMAP_SQL = [
    "UPDATE agents SET model_preference = :new WHERE model_preference = :old",
    "UPDATE agent_versions SET model_preference = :new WHERE model_preference = :old",
    "UPDATE agent_templates SET model_preference = :new WHERE model_preference = :old",
]

_COLUMNS = ("model_id", "display_name", "provider", "description", "input_price", "output_price",
            "cache_read_price", "cache_write_price", "long_context_threshold", "long_input_price",
            "long_output_price", "credit_cost", "is_free_tier", "min_tier", "context_window",
            "max_output_tokens", "supports_tools", "supports_vision", "supports_streaming", "icon",
            "color", "sort_order")


def upgrade() -> None:
    op.add_column("ai_models", sa.Column("long_context_threshold", sa.Integer(), nullable=True))
    op.add_column("ai_models", sa.Column("long_input_price", sa.DECIMAL(10, 4), nullable=True))
    op.add_column("ai_models", sa.Column("long_output_price", sa.DECIMAL(10, 4), nullable=True))
    op.add_column("ai_models", sa.Column("min_tier", sa.String(20), nullable=True))

    bind = op.get_bind()
    for row in _NEW:
        values = {c: row[c] for c in _COLUMNS}
        exists = bind.execute(sa.text("SELECT 1 FROM ai_models WHERE model_id = :m"), {"m": row["model_id"]}).scalar()
        if exists:
            # The weekly catalog poll may have added a placeholder row: make it the real one.
            sets = ", ".join(f"{c} = :{c}" for c in _COLUMNS if c != "model_id")
            bind.execute(sa.text(f"UPDATE ai_models SET {sets}, is_active = true, needs_pricing = false, "
                                 "updated_at = now() WHERE model_id = :model_id"), values)
        else:
            cols = ", ".join(_COLUMNS)
            params = ", ".join(f":{c}" for c in _COLUMNS)
            bind.execute(sa.text(f"INSERT INTO ai_models (id, {cols}, is_active, needs_pricing) "
                                 f"VALUES (:id, {params}, true, false)"), {"id": str(uuid.uuid4()), **values})

    for old, new in _REPLACED.items():
        for sql in _REMAP_SQL:
            bind.execute(sa.text(sql), {"old": old, "new": new})
        bind.execute(sa.text("UPDATE ai_models SET is_active = false WHERE model_id = :m"), {"m": old})


def downgrade() -> None:
    bind = op.get_bind()
    back = {"claude-haiku-5-5": "claude-haiku-4-5-20251001", "gpt-6-luna": "gpt-5.4-nano",
            "gpt-6.1-terra": "gpt-5.4-mini", "gemini-4-hydrogen": "gemini-3.8-flash",
            "gemini-4-carbon": "gemini-3.8-flash", "claude-fable-5-2": "claude-opus-5-5"}
    for old in _REPLACED:
        bind.execute(sa.text("UPDATE ai_models SET is_active = true WHERE model_id = :m"), {"m": old})
    for new, old in back.items():
        for sql in _REMAP_SQL:
            bind.execute(sa.text(sql), {"old": new, "new": old})
        bind.execute(sa.text("DELETE FROM ai_models WHERE model_id = :m"), {"m": new})
    op.drop_column("ai_models", "min_tier")
    op.drop_column("ai_models", "long_output_price")
    op.drop_column("ai_models", "long_input_price")
    op.drop_column("ai_models", "long_context_threshold")
