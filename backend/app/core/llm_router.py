import logging
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.providers import LLMResponse, StreamEvent, get_adapter
from app.tools.base import Tool

logger = logging.getLogger(__name__)

# ── In-memory model cache ───────────────────────────────────
_CACHE_TTL_SECONDS = 300  # 5 minutes


@dataclass
class _ModelInfo:
    model_id: str
    provider: str
    credit_cost: int
    input_price: float
    output_price: float
    is_free_tier: bool
    max_output_tokens: int


@dataclass
class _ModelCache:
    models: dict[str, _ModelInfo] = field(default_factory=dict)
    loaded_at: float = 0.0

    @property
    def is_expired(self) -> bool:
        return time.monotonic() - self.loaded_at > _CACHE_TTL_SECONDS


_cache = _ModelCache()


async def _load_models(db: AsyncSession) -> dict[str, _ModelInfo]:
    """Load active models from DB into cache."""
    from app.models.ai_model import AIModel

    result = await db.execute(
        select(
            AIModel.model_id,
            AIModel.provider,
            AIModel.credit_cost,
            AIModel.input_price,
            AIModel.output_price,
            AIModel.is_free_tier,
            AIModel.max_output_tokens,
        ).where(AIModel.is_active.is_(True))
    )
    rows = result.all()

    models = {}
    for row in rows:
        models[row.model_id] = _ModelInfo(
            model_id=row.model_id,
            provider=row.provider,
            credit_cost=int(row.credit_cost),
            input_price=float(row.input_price),
            output_price=float(row.output_price),
            is_free_tier=row.is_free_tier,
            max_output_tokens=int(row.max_output_tokens),
        )

    _cache.models = models
    _cache.loaded_at = time.monotonic()
    logger.info("Loaded %d AI models from database", len(models))
    return models


async def get_models(db: AsyncSession) -> dict[str, _ModelInfo]:
    """Get model registry, loading from DB if cache expired."""
    if _cache.is_expired or not _cache.models:
        return await _load_models(db)
    return _cache.models


def invalidate_model_cache() -> None:
    """Force reload on next access (call after admin updates)."""
    _cache.loaded_at = 0.0


# ── Fallback constants (used if DB is empty) ─────────────────
_FALLBACK_PROVIDER: dict[str, str] = {
    "gemini-2.5-flash": "google",
    "gemini-2.5-pro": "google",
    "claude-haiku-4-5-20251001": "anthropic",
    "claude-sonnet-4-6": "anthropic",
    "claude-opus-4-6": "anthropic",
    "gpt-4.1-nano": "openai",
    "gpt-4.1-mini": "openai",
    "o4-mini": "openai",
}

_DEFAULT_FREE_MODEL = "gemini-2.5-flash"


# ── Concurrent run limits per tier ───────────────────────────
TIER_CONCURRENT_LIMITS: dict[str, int] = {
    "free": 3,
    "pro": 10,
    "business": 100,
}


def get_provider(model: str, db_models: dict[str, _ModelInfo] | None = None) -> str:
    """Return provider name for a model ID."""
    if db_models and model in db_models:
        return db_models[model].provider
    # Fallback to cache
    if model in _cache.models:
        return _cache.models[model].provider
    # Fallback to hardcoded
    provider = _FALLBACK_PROVIDER.get(model)
    if not provider:
        raise ValueError(f"Unknown model: {model}")
    return provider


def get_credit_cost(model: str, db_models: dict[str, _ModelInfo] | None = None) -> int:
    """Return credit cost for a model."""
    if db_models and model in db_models:
        return db_models[model].credit_cost
    if model in _cache.models:
        return _cache.models[model].credit_cost
    return 1


def get_max_output_tokens(model: str, db_models: dict[str, _ModelInfo] | None = None) -> int:
    """Return max output tokens for a model from DB config."""
    if db_models and model in db_models:
        return db_models[model].max_output_tokens
    if model in _cache.models:
        return _cache.models[model].max_output_tokens
    return 4096


def get_concurrent_limit(tier: str) -> int:
    """Return max concurrent runs for a tier."""
    return TIER_CONCURRENT_LIMITS.get(tier, 3)


def estimate_cost(
    model: str, input_tokens: int, output_tokens: int,
    db_models: dict[str, _ModelInfo] | None = None,
) -> float:
    """Approximate cost in USD based on pricing from DB."""
    info = (db_models or _cache.models).get(model)
    if info:
        in_price, out_price = info.input_price, info.output_price
    else:
        in_price, out_price = 3.00, 15.00
    return (input_tokens * in_price + output_tokens * out_price) / 1_000_000


# ── Heuristic thresholds for auto model selection ────────────
_COMPLEX_KEYWORDS = {"analyze", "research", "compare", "summarize", "write", "generate", "create"}
_COMPLEX_TASK_LEN = 500


def select_model(
    tier: str, agent_model_preference: str, task: str,
    db_models: dict[str, _ModelInfo] | None = None,
) -> str:
    """Select LLM model based on user tier + agent config + task complexity."""
    models = db_models or _cache.models

    # Build free-tier set from DB
    free_models = {m_id for m_id, m in models.items() if m.is_free_tier}

    # Find cheapest model (lowest credit_cost, prefer google for free tier)
    cheapest = _DEFAULT_FREE_MODEL
    if models:
        cheapest_info = min(models.values(), key=lambda m: (m.credit_cost, m.model_id))
        cheapest = cheapest_info.model_id

    if agent_model_preference not in ("auto", ""):
        if tier == "free" and agent_model_preference not in free_models:
            return cheapest
        return agent_model_preference

    if tier == "free":
        return cheapest

    # Simple heuristic for paid tiers
    task_lower = task.lower()
    is_complex = len(task) > _COMPLEX_TASK_LEN or any(kw in task_lower for kw in _COMPLEX_KEYWORDS)

    # Find best model per tier from DB
    # balanced = credit_cost 3, premium = highest credit_cost
    sorted_models = sorted(models.values(), key=lambda m: m.credit_cost, reverse=True)
    premium = sorted_models[0].model_id if sorted_models else cheapest
    balanced = next(
        (m.model_id for m in sorted_models if m.credit_cost == 3 and m.provider == "anthropic"),
        next((m.model_id for m in sorted_models if m.credit_cost == 3), cheapest),
    )

    if tier == "business" and is_complex:
        return premium
    return balanced if is_complex else cheapest


async def call_llm(
    model: str,
    system_prompt: str,
    messages: list[dict],
    tools: list[Tool] | None = None,
    max_tokens: int = 4096,
    api_key: str | None = None,
) -> LLMResponse:
    """Call LLM via the appropriate provider adapter."""
    provider = get_provider(model)
    adapter = get_adapter(provider)
    return await adapter.call(
        model=model,
        system_prompt=system_prompt,
        messages=messages,
        tools=tools,
        max_tokens=max_tokens,
        api_key=api_key,
    )


async def stream_llm(
    model: str,
    system_prompt: str,
    messages: list[dict],
    tools: list[Tool] | None = None,
    max_tokens: int = 4096,
    api_key: str | None = None,
    response_holder: list[LLMResponse] | None = None,
) -> AsyncIterator[StreamEvent]:
    """Stream LLM response via the appropriate provider adapter."""
    provider = get_provider(model)
    adapter = get_adapter(provider)
    async for event in adapter.stream(
        model=model,
        system_prompt=system_prompt,
        messages=messages,
        tools=tools,
        max_tokens=max_tokens,
        api_key=api_key,
        response_holder=response_holder,
    ):
        yield event
