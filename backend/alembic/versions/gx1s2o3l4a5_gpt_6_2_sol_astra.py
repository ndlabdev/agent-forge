"""GPT-6.2 Sol and Astra, now that GPT-6 goes through the Responses API.

Left out of ml1n2u3p4n5 because on /v1/chat/completions they refuse function
tools; through /v1/responses (core/providers/openai_responses.py) both ran
tool loops, parallel calls, structured output and images live on 2026-11-24.

  gpt-6.2-sol    $2 / $10  (cache $0.10; $4 / $15 over 272K input)   3 credits
  gpt-6.2-astra  $8 / $40  (cache $0.40; $16 / $60 over 272K input) 12 credits, Business only

Revision ID: gx1s2o3l4a5
Revises: ml1n2u3p4n5
Create Date: 2026-11-24
"""
import uuid

import sqlalchemy as sa
from alembic import op

revision = "gx1s2o3l4a5"
down_revision = "ml1n2u3p4n5"
branch_labels = None
depends_on = None

_ROWS = [
    {"model_id": "gpt-6.2-sol", "display_name": "GPT-6.2 Sol", "provider": "openai",
     "description": "OpenAI's balanced GPT-6.2 model — reasoning and tools for everyday agent work",
     "input_price": 2.00, "output_price": 10.00, "cache_read_price": 0.10, "cache_write_price": None,
     "long_context_threshold": 272000, "long_input_price": 4.00, "long_output_price": 15.00,
     "credit_cost": 3, "is_free_tier": False, "min_tier": None, "context_window": 1050000,
     "max_output_tokens": 128000, "supports_tools": True, "supports_vision": True, "supports_streaming": True,
     "icon": "i-lucide-brain", "color": "#10b981", "sort_order": 2},
    {"model_id": "gpt-6.2-astra", "display_name": "GPT-6.2 Astra", "provider": "openai",
     "description": "OpenAI's flagship — the hardest reasoning and coding",
     "input_price": 8.00, "output_price": 40.00, "cache_read_price": 0.40, "cache_write_price": None,
     "long_context_threshold": 272000, "long_input_price": 16.00, "long_output_price": 60.00,
     "credit_cost": 12, "is_free_tier": False, "min_tier": "business", "context_window": 1050000,
     "max_output_tokens": 128000, "supports_tools": True, "supports_vision": True, "supports_streaming": True,
     "icon": "i-lucide-crown", "color": "#059669", "sort_order": 4},
]


def upgrade() -> None:
    bind = op.get_bind()
    for row in _ROWS:
        cols = list(row)
        if bind.execute(sa.text("SELECT 1 FROM ai_models WHERE model_id = :m"), {"m": row["model_id"]}).scalar():
            # The weekly catalog poll may have added it unpriced: make it the real row.
            sets = ", ".join(f"{c} = :{c}" for c in cols if c != "model_id")
            bind.execute(sa.text(f"UPDATE ai_models SET {sets}, is_active = true, needs_pricing = false, "
                                 "updated_at = now() WHERE model_id = :model_id"), row)
        else:
            bind.execute(sa.text(f"INSERT INTO ai_models (id, {', '.join(cols)}, is_active, needs_pricing) "
                                 f"VALUES (:id, {', '.join(':' + c for c in cols)}, true, false)"),
                         {"id": str(uuid.uuid4()), **row})


def downgrade() -> None:
    bind = op.get_bind()
    for row in _ROWS:
        bind.execute(sa.text("UPDATE agents SET model_preference = 'gpt-6.1-terra' WHERE model_preference = :m"),
                     {"m": row["model_id"]})
        bind.execute(sa.text("DELETE FROM ai_models WHERE model_id = :m"), {"m": row["model_id"]})
