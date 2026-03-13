"""Create ai_models table with seed data.

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-03-13

"""
import uuid

from alembic import op
import sqlalchemy as sa

revision = "b2c3d4e5f6a7"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None

_MODELS = [
    # ── Anthropic ─────────────────────────────────────────────
    {
        "model_id": "claude-haiku-4-5-20251001",
        "display_name": "Claude Haiku 4.5",
        "provider": "anthropic",
        "description": "Fastest Claude model with near-frontier intelligence",
        "input_price": 1.00,
        "output_price": 5.00,
        "credit_cost": 1,
        "is_free_tier": True,
        "context_window": 200000,
        "max_output_tokens": 64000,
        "supports_tools": True,
        "supports_vision": True,
        "supports_streaming": True,
        "icon": "i-lucide-zap",
        "color": "#34d399",
        "sort_order": 1,
    },
    {
        "model_id": "claude-sonnet-4-6",
        "display_name": "Claude Sonnet 4.6",
        "provider": "anthropic",
        "description": "Best balance of speed and intelligence for everyday tasks",
        "input_price": 3.00,
        "output_price": 15.00,
        "credit_cost": 3,
        "is_free_tier": False,
        "context_window": 200000,
        "max_output_tokens": 64000,
        "supports_tools": True,
        "supports_vision": True,
        "supports_streaming": True,
        "icon": "i-lucide-brain",
        "color": "#60a5fa",
        "sort_order": 2,
    },
    {
        "model_id": "claude-opus-4-6",
        "display_name": "Claude Opus 4.6",
        "provider": "anthropic",
        "description": "Most intelligent model for complex reasoning and coding",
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
    # ── OpenAI ────────────────────────────────────────────────
    {
        "model_id": "gpt-4.1-nano",
        "display_name": "GPT-4.1 Nano",
        "provider": "openai",
        "description": "Ultra-fast and cheapest OpenAI model for simple tasks",
        "input_price": 0.10,
        "output_price": 0.40,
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
    {
        "model_id": "gpt-4.1-mini",
        "display_name": "GPT-4.1 Mini",
        "provider": "openai",
        "description": "Balanced OpenAI model with excellent instruction following",
        "input_price": 0.40,
        "output_price": 1.60,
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
    {
        "model_id": "o4-mini",
        "display_name": "o4-mini",
        "provider": "openai",
        "description": "Advanced reasoning model for math, science, and coding",
        "input_price": 1.10,
        "output_price": 4.40,
        "credit_cost": 5,
        "is_free_tier": False,
        "context_window": 200000,
        "max_output_tokens": 100000,
        "supports_tools": True,
        "supports_vision": True,
        "supports_streaming": True,
        "icon": "i-lucide-sparkles",
        "color": "#f59e0b",
        "sort_order": 3,
    },
    # ── Google ────────────────────────────────────────────────
    {
        "model_id": "gemini-2.5-flash",
        "display_name": "Gemini 2.5 Flash",
        "provider": "google",
        "description": "Fast and free Google model for high-volume tasks",
        "input_price": 0.30,
        "output_price": 2.50,
        "credit_cost": 1,
        "is_free_tier": True,
        "context_window": 1000000,
        "max_output_tokens": 65536,
        "supports_tools": True,
        "supports_vision": True,
        "supports_streaming": True,
        "icon": "i-lucide-zap",
        "color": "#38bdf8",
        "sort_order": 1,
    },
    {
        "model_id": "gemini-2.5-pro",
        "display_name": "Gemini 2.5 Pro",
        "provider": "google",
        "description": "Advanced Google model with deep reasoning capabilities",
        "input_price": 1.25,
        "output_price": 10.00,
        "credit_cost": 3,
        "is_free_tier": False,
        "context_window": 1000000,
        "max_output_tokens": 65536,
        "supports_tools": True,
        "supports_vision": True,
        "supports_streaming": True,
        "icon": "i-lucide-brain",
        "color": "#2dd4bf",
        "sort_order": 2,
    },
]


def upgrade() -> None:
    op.create_table(
        "ai_models",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("model_id", sa.String(100), unique=True, nullable=False),
        sa.Column("display_name", sa.String(100), nullable=False),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("input_price", sa.DECIMAL(10, 4), nullable=False, server_default="0"),
        sa.Column("output_price", sa.DECIMAL(10, 4), nullable=False, server_default="0"),
        sa.Column("credit_cost", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_free_tier", sa.Boolean(), server_default="false"),
        sa.Column("context_window", sa.Integer(), server_default="200000"),
        sa.Column("max_output_tokens", sa.Integer(), server_default="4096"),
        sa.Column("supports_tools", sa.Boolean(), server_default="true"),
        sa.Column("supports_vision", sa.Boolean(), server_default="true"),
        sa.Column("supports_streaming", sa.Boolean(), server_default="true"),
        sa.Column("icon", sa.String(50), server_default="'i-lucide-brain'"),
        sa.Column("color", sa.String(20), server_default="'#60a5fa'"),
        sa.Column("is_active", sa.Boolean(), server_default="true"),
        sa.Column("sort_order", sa.Integer(), server_default="0"),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.func.now()),
    )

    # Index for provider
    op.create_index("idx_ai_models_provider", "ai_models", ["provider"])

    # Partial index for active models by provider
    op.create_index(
        "idx_ai_models_active_provider",
        "ai_models",
        ["provider", "sort_order"],
        postgresql_where=sa.text("is_active = true"),
    )

    # Partial index for free tier active models
    op.create_index(
        "idx_ai_models_active_tier",
        "ai_models",
        ["is_free_tier", "sort_order"],
        postgresql_where=sa.text("is_active = true"),
    )

    # Seed data
    ai_models_table = sa.table(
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
        sa.column("sort_order", sa.Integer),
    )

    op.bulk_insert(
        ai_models_table,
        [{"id": str(uuid.uuid4()), **m} for m in _MODELS],
    )


def downgrade() -> None:
    op.drop_index("idx_ai_models_active_tier", table_name="ai_models")
    op.drop_index("idx_ai_models_active_provider", table_name="ai_models")
    op.drop_index("idx_ai_models_provider", table_name="ai_models")
    op.drop_table("ai_models")
