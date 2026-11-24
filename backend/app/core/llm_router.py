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
    supports_vision: bool = True
    # $ per 1M cached tokens. None → derive from input_price via the
    # provider's default multiplier (see _DEFAULT_CACHE_MULTIPLIERS).
    cache_read_price: float | None = None
    cache_write_price: float | None = None
    # Above this many input tokens a call is priced at the long prices.
    long_context_threshold: int | None = None
    long_input_price: float | None = None
    long_output_price: float | None = None
    # The least plan that may pick it (None: Free if is_free_tier, else Pro).
    min_tier: str | None = None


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
            AIModel.supports_vision,
            AIModel.cache_read_price,
            AIModel.cache_write_price,
            AIModel.long_context_threshold,
            AIModel.long_input_price,
            AIModel.long_output_price,
            AIModel.min_tier,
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
            supports_vision=bool(row.supports_vision),
            cache_read_price=float(row.cache_read_price) if row.cache_read_price is not None else None,
            cache_write_price=float(row.cache_write_price) if row.cache_write_price is not None else None,
            long_context_threshold=row.long_context_threshold,
            long_input_price=float(row.long_input_price) if row.long_input_price is not None else None,
            long_output_price=float(row.long_output_price) if row.long_output_price is not None else None,
            min_tier=row.min_tier,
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


def _clear_model_cache_local() -> None:
    """Drop in-memory cache only — no pubsub. Called by invalidation listener."""
    _cache.loaded_at = 0.0


async def invalidate_model_cache() -> None:
    """Force reload on next access AND notify other workers via Redis pubsub.

    See PRODUCTION_AUDIT CRIT-REL-3. Without the pubsub leg, each worker
    process kept its own stale cache for up to 5min after an admin update.
    """
    from app.core.cache_invalidation import publish_invalidation
    _clear_model_cache_local()
    await publish_invalidation("ai_models")


# Register local-clear handler at import time so the invalidation listener
# (started in app lifespan / worker bootstrap) can dispatch to us.
def _register_handler() -> None:
    from app.core.cache_invalidation import register_cache_handler
    register_cache_handler("ai_models", _clear_model_cache_local)


_register_handler()


# ── Fallback constants (used if DB is empty) ─────────────────
# Deprecated IDs are kept for safety: an older agent row pointing at one of
# them won't blow up with "Unknown model" before the runtime remap kicks in.
_FALLBACK_PROVIDER: dict[str, str] = {
    "gemini-3.5-flash-lite": "google",
    "gemini-4-hydrogen": "google",
    "gemini-4-carbon": "google",
    "claude-haiku-5-5": "anthropic",
    "claude-sonnet-5-5": "anthropic",
    "claude-opus-5-5": "anthropic",
    "claude-fable-5-2": "anthropic",
    "gpt-6-luna": "openai",
    "gpt-6.1-terra": "openai",
    "gpt-6.2-sol": "openai",
    "gpt-6.2-astra": "openai",
    # Deprecated — left in for graceful fallback only.
    "gemini-3.8-flash": "google",
    "claude-haiku-4-5-20251001": "anthropic",
    "gpt-5.4-nano": "openai",
    "gpt-5.4-mini": "openai",
    "gpt-5.1": "openai",
    "gemini-2.5-flash": "google",
    "gemini-2.5-pro": "google",
    "claude-sonnet-4-6": "anthropic",
    "claude-opus-4-8": "anthropic",
    "claude-opus-4-7": "anthropic",
    "claude-opus-4-6": "anthropic",
    "gpt-4.1-nano": "openai",
    "gpt-4.1-mini": "openai",
    "o4-mini": "openai",
}

_DEFAULT_FREE_MODEL = "gemini-3.5-flash-lite"


# ── Concurrent run limits per tier ───────────────────────────
TIER_CONCURRENT_LIMITS: dict[str, int] = {
    "free": 3,
    "pro": 10,
    "business": 100,
}


def _fake_enabled(model: str) -> bool:
    from app.config import get_settings
    from app.core.providers.fake_adapter import FAKE_MODEL_ID
    return model == FAKE_MODEL_ID and get_settings().FAKE_LLM_ENABLED


def get_provider(model: str, db_models: dict[str, _ModelInfo] | None = None) -> str:
    """Return provider name for a model ID."""
    if _fake_enabled(model):
        return "fake"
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


# Default cache pricing as a multiple of the model's input price, used when the
# ai_models row has no explicit cache_read_price / cache_write_price.
# (read, write). Anthropic: 5-minute cache write 1.25x, read 0.1x.
# OpenAI / Gemini caching is automatic with no write surcharge; the read
# discount varies by model, so these defaults are deliberately conservative
# (they over- rather than under-estimate cost). Set exact per-model prices on
# the ai_models row to be precise.
_DEFAULT_CACHE_MULTIPLIERS: dict[str, tuple[float, float]] = {
    "anthropic": (0.10, 1.25),
    "openai": (0.50, 1.00),
    "google": (0.25, 1.00),
}
_NO_CACHE_DISCOUNT = (1.00, 1.00)


def estimate_cost(
    model: str, input_tokens: int, output_tokens: int,
    db_models: dict[str, _ModelInfo] | None = None,
    *,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
) -> float:
    """Approximate cost in USD based on pricing from DB.

    *input_tokens* is the TOTAL prompt size (see LLMResponse); the cache
    counts are subsets of it and are billed at the cache rates instead of
    the normal input rate.
    """
    info = (db_models or _cache.models).get(model)
    if info:
        in_price, out_price = info.input_price, info.output_price
        read_mult, write_mult = _DEFAULT_CACHE_MULTIPLIERS.get(info.provider, _NO_CACHE_DISCOUNT)
        read_price = info.cache_read_price if info.cache_read_price is not None else in_price * read_mult
        write_price = info.cache_write_price if info.cache_write_price is not None else in_price * write_mult
        if (info.long_context_threshold and input_tokens > info.long_context_threshold
                and info.long_input_price is not None and in_price > 0):
            # A long prompt: the whole call at the long prices, cache rates scaled with input.
            scale = info.long_input_price / in_price
            in_price, read_price, write_price = info.long_input_price, read_price * scale, write_price * scale
            out_price = info.long_output_price if info.long_output_price is not None else out_price
    else:
        # Unknown model: no cache discount, so cost is never under-estimated.
        in_price, out_price = 3.00, 15.00
        read_price = write_price = in_price

    # Defensive clamps — a provider reporting more cached than total tokens
    # must not produce a negative uncached count.
    cache_read = max(0, min(cache_read_tokens, input_tokens))
    cache_write = max(0, min(cache_write_tokens, input_tokens - cache_read))
    uncached = input_tokens - cache_read - cache_write

    return (
        uncached * in_price
        + cache_read * read_price
        + cache_write * write_price
        + output_tokens * out_price
    ) / 1_000_000


# ── Heuristic thresholds for auto model selection ────────────
_COMPLEX_KEYWORDS = {"analyze", "research", "compare", "summarize", "write", "generate", "create"}
_COMPLEX_TASK_LEN = 500


def supports_vision(model: str, db_models: dict[str, _ModelInfo] | None = None) -> bool:
    """Fail-closed: if model is unknown, assume no vision support."""
    info = (db_models or _cache.models).get(model)
    return bool(info.supports_vision) if info else False


_TIER_RANK = {"free": 0, "pro": 1, "business": 2}

# Auto routing never picks a model above this many credits: the premium
# models (Claude Fable 5.2, 12 credits) run only when an agent is set to one.
AUTO_MAX_CREDITS = 5


def allowed_on(model: _ModelInfo, tier: str) -> bool:
    """Whether a plan may run *model*: its min_tier, else Free for a free-tier
    model and Pro for the rest."""
    least = model.min_tier or ("free" if model.is_free_tier else "pro")
    return _TIER_RANK.get(tier, 0) >= _TIER_RANK.get(least, 1)


def select_model(
    tier: str, agent_model_preference: str, task: str,
    db_models: dict[str, _ModelInfo] | None = None,
    has_images: bool = False,
    unavailable: frozenset[str] = frozenset(),
    unavailable_models: frozenset[str] = frozenset(),
) -> str:
    """Select LLM model based on user tier + agent config + task complexity.

    When *has_images* is True, only vision-capable models are eligible.
    Fail-closed: unknown models are treated as non-vision when has_images is True.
    *unavailable*: providers whose platform quota is used up (core/provider_health)
    — routing picks among the others while any is left; a model the agent is
    pinned to is kept. *unavailable_models*: the same for single models.
    """
    if _fake_enabled(agent_model_preference) and not has_images:
        return agent_model_preference  # load tests (FAKE_LLM_ENABLED only)
    models = db_models or _cache.models
    if unavailable or unavailable_models:
        pinned = agent_model_preference not in ("auto", "") and agent_model_preference in models
        reachable = {k: m for k, m in models.items()
                     if m.provider not in unavailable and k not in unavailable_models}
        if reachable and not pinned:
            models = reachable

    def _vision_ok(model_id: str) -> bool:
        if not has_images:
            return True
        m = models.get(model_id)
        return bool(m.supports_vision) if m else False  # fail-closed

    # What this plan may run (and see images, when it must).
    eligible = [m for m in models.values() if _vision_ok(m.model_id) and allowed_on(m, tier)]

    # Find cheapest model (lowest credit_cost) among eligible
    cheapest = _DEFAULT_FREE_MODEL
    if eligible:
        cheapest_info = min(eligible, key=lambda m: (m.credit_cost, m.model_id))
        cheapest = cheapest_info.model_id

    # Honour an explicit preference only if it's still in the active catalog.
    # A preference that's no longer present (model deactivated/hard-deleted by an
    # admin — model_preference is a bare string, not a FK) is treated as "auto"
    # so the agent falls through to tier-appropriate routing instead of being
    # returned verbatim and later crashing get_provider/get_credit_cost with
    # "Unknown model" (which, in the worker, left runs stuck before the try/except).
    if agent_model_preference not in ("auto", "") and agent_model_preference in models:
        # If user picked a non-vision model but sent images, fall back to cheapest vision-capable
        if has_images and not _vision_ok(agent_model_preference):
            return cheapest
        if not allowed_on(models[agent_model_preference], tier):
            return cheapest
        return agent_model_preference

    if tier == "free":
        return cheapest

    # Simple heuristic for paid tiers
    task_lower = task.lower()
    is_complex = len(task) > _COMPLEX_TASK_LEN or any(kw in task_lower for kw in _COMPLEX_KEYWORDS)

    sorted_models = sorted(
        (m for m in eligible if m.credit_cost <= AUTO_MAX_CREDITS), key=lambda m: m.credit_cost, reverse=True)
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
    output_schema: dict | None = None,
) -> LLMResponse:
    """Call LLM via the appropriate provider adapter."""
    provider = get_provider(model)
    adapter = get_adapter(provider)
    response = await adapter.call(
        model=model,
        system_prompt=system_prompt,
        messages=messages,
        tools=tools,
        max_tokens=max_tokens,
        api_key=api_key,
        output_schema=output_schema,
    )
    _record_prompt_token_metrics(provider, model, response)
    return response


async def stream_llm(
    model: str,
    system_prompt: str,
    messages: list[dict],
    tools: list[Tool] | None = None,
    max_tokens: int = 4096,
    api_key: str | None = None,
    response_holder: list[LLMResponse] | None = None,
    output_schema: dict | None = None,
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
        output_schema=output_schema,
    ):
        yield event
    if response_holder:
        _record_prompt_token_metrics(provider, model, response_holder[-1])


def _record_prompt_token_metrics(provider: str, model: str, response: LLMResponse) -> None:
    """Export prompt / prompt-cache token counts. Never raises."""
    try:
        from app.core.metrics import llm_prompt_tokens_total
        llm_prompt_tokens_total.labels(provider, model, "input").inc(response.input_tokens)
        if response.cache_read_tokens:
            llm_prompt_tokens_total.labels(provider, model, "cache_read").inc(response.cache_read_tokens)
        if response.cache_write_tokens:
            llm_prompt_tokens_total.labels(provider, model, "cache_write").inc(response.cache_write_tokens)
    except Exception as exc:  # metrics must never break an LLM call
        logger.debug("prompt_token_metrics_failed err=%s", type(exc).__name__)
