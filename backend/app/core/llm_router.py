import hashlib
import json
import logging

import anthropic

from app.config import get_settings
from app.core.redis_client import get_redis

logger = logging.getLogger(__name__)
settings = get_settings()

_client: anthropic.AsyncAnthropic | None = None

LLM_CACHE_TTL = 3600  # 1 hour


def _get_client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        _client = anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)
    return _client


# Model IDs
HAIKU = "claude-haiku-4-5-20251001"
SONNET = "claude-sonnet-4-6"
OPUS = "claude-opus-4-6"

# Credit cost per model (pre-deducted before run starts)
MODEL_CREDIT_COST: dict[str, int] = {
    HAIKU: 1,
    SONNET: 3,
    OPUS: 15,
}

# Concurrent run limits per tier
TIER_CONCURRENT_LIMITS: dict[str, int] = {
    "free": 3,
    "pro": 10,
    "business": 100,  # effectively unlimited
}


def get_credit_cost(model: str) -> int:
    """Return credit cost for a model. Defaults to 1 for unknown models."""
    return MODEL_CREDIT_COST.get(model, 1)


def get_concurrent_limit(tier: str) -> int:
    """Return max concurrent runs for a tier."""
    return TIER_CONCURRENT_LIMITS.get(tier, 3)


# Heuristic thresholds
_COMPLEX_KEYWORDS = {"analyze", "research", "compare", "summarize", "write", "generate", "create"}
_COMPLEX_TASK_LEN = 500  # chars


def select_model(tier: str, agent_model_preference: str, task: str) -> str:
    """Select LLM model based on user tier + agent config + task complexity."""
    if agent_model_preference not in ("auto", ""):
        return agent_model_preference

    # Free tier always gets cheapest model
    if tier == "free":
        return HAIKU

    # Simple heuristic for paid tiers
    task_lower = task.lower()
    is_complex = len(task) > _COMPLEX_TASK_LEN or any(kw in task_lower for kw in _COMPLEX_KEYWORDS)

    if tier == "business" and is_complex:
        return OPUS
    return SONNET if is_complex else HAIKU


def _cache_key(model: str, system_prompt: str, messages: list[dict], tools: list[dict] | None) -> str:
    payload = {"model": model, "system": system_prompt, "messages": messages, "tools": tools or []}
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=True)
    return f"llm:{hashlib.sha256(raw.encode()).hexdigest()}"


async def call_llm(
    model: str,
    system_prompt: str,
    messages: list[dict],
    tools: list[dict] | None = None,
    max_tokens: int = 4096,
    api_key: str | None = None,
) -> anthropic.types.Message:
    """Call Anthropic API with Redis caching for simple (non-tool) calls."""
    # Only cache non-BYOK, non-tool calls — tool-use responses contain unique
    # tool_use_ids that must not be reused across different conversations
    use_cache = not api_key and not tools
    cache_key = _cache_key(model, system_prompt, messages, tools) if use_cache else ""

    if use_cache:
        try:
            redis = await get_redis()
            cached = await redis.get(cache_key)
            if cached:
                logger.debug("LLM cache hit: %s", cache_key)
                return anthropic.types.Message.model_validate(json.loads(cached))
        except Exception as exc:
            logger.warning("LLM cache read failed (falling back to API): %s", exc)

    kwargs: dict = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system_prompt,
        "messages": messages,
    }
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = {"type": "auto"}

    client = anthropic.AsyncAnthropic(api_key=api_key) if api_key else _get_client()
    response = await client.messages.create(**kwargs)

    if use_cache:
        try:
            redis = await get_redis()
            await redis.setex(cache_key, LLM_CACHE_TTL, json.dumps(response.model_dump()))
        except Exception as exc:
            logger.warning("LLM cache write failed: %s", exc)

    return response
