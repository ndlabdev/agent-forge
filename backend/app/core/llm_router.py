import collections
import hashlib
import logging
import threading

import anthropic
import httpx

from app.config import get_settings

_LLM_TIMEOUT = httpx.Timeout(connect=10.0, read=90.0, write=10.0, pool=10.0)

logger = logging.getLogger(__name__)
settings = get_settings()

_client: anthropic.AsyncAnthropic | None = None
_client_lock = threading.Lock()


def _get_client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                _client = anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY, timeout=_LLM_TIMEOUT)
    return _client


# Cache BYOK clients by key hash (LRU eviction) — only hash stored, not raw API key
_byok_clients: collections.OrderedDict[str, anthropic.AsyncAnthropic] = collections.OrderedDict()
_byok_lock = threading.Lock()
_BYOK_MAX_CLIENTS = 128


def _get_byok_client(key_hash: str, api_key: str) -> anthropic.AsyncAnthropic:
    """Cache BYOK clients by key hash to reuse HTTP connection pools (LRU eviction)."""
    with _byok_lock:
        if key_hash in _byok_clients:
            _byok_clients.move_to_end(key_hash)
            return _byok_clients[key_hash]
        if len(_byok_clients) >= _BYOK_MAX_CLIENTS:
            _byok_clients.popitem(last=False)  # evict least recently used
        client = anthropic.AsyncAnthropic(api_key=api_key, timeout=_LLM_TIMEOUT)
        _byok_clients[key_hash] = client
        return client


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
        # Enforce tier restrictions — free users cannot use expensive models
        if tier == "free" and agent_model_preference != HAIKU:
            return HAIKU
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


async def call_llm(
    model: str,
    system_prompt: str,
    messages: list[dict],
    tools: list[dict] | None = None,
    max_tokens: int = 4096,
    api_key: str | None = None,
) -> anthropic.types.Message:
    """Call Anthropic API. No caching — each agent run must get a fresh response."""
    kwargs: dict = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system_prompt,
        "messages": messages,
    }
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = {"type": "auto"}

    if api_key:
        key_hash = hashlib.sha256(api_key.encode()).hexdigest()[:16]
        client = _get_byok_client(key_hash, api_key)
    else:
        client = _get_client()
    return await client.messages.create(**kwargs)
