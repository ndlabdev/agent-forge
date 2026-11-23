"""Model prices as the providers publish them (2026-11-23 check).

- Claude Sonnet 5.5: cache reads are $0.10 / 1M (not $0.20).
- GPT-5.1: $1.25 in / $10 out (was $2.50 / $15), cache reads $0.125.
- GPT-5.4 Mini / Nano: cache reads $0.075 / $0.02 (were unset: the default
  multiplier applied).

Only the provider prices change — what a run costs in credits (credit_cost)
is a pricing decision and stays as it is.

Revision ID: pz1m2o3d4e5
Revises: og1g2r3d4f5
Create Date: 2026-11-23

"""
import sqlalchemy as sa
from alembic import op

revision = "pz1m2o3d4e5"
down_revision = "og1g2r3d4f5"
branch_labels = None
depends_on = None

_NEW = {
    "claude-sonnet-5-5": {"cache_read_price": 0.10},
    "gpt-5.1": {"input_price": 1.25, "output_price": 10.0, "cache_read_price": 0.125},
    "gpt-5.4-mini": {"cache_read_price": 0.075},
    "gpt-5.4-nano": {"cache_read_price": 0.02},
}
_OLD = {
    "claude-sonnet-5-5": {"cache_read_price": 0.20},
    "gpt-5.1": {"input_price": 2.50, "output_price": 15.0, "cache_read_price": None},
    "gpt-5.4-mini": {"cache_read_price": None},
    "gpt-5.4-nano": {"cache_read_price": None},
}


def _apply(values: dict) -> None:
    conn = op.get_bind()
    for model_id, cols in values.items():
        sets = ", ".join(f"{c} = :{c}" for c in cols)
        conn.execute(sa.text(f"UPDATE ai_models SET {sets} WHERE model_id = :model_id"), {**cols, "model_id": model_id})


def upgrade() -> None:
    _apply(_NEW)


def downgrade() -> None:
    _apply(_OLD)
