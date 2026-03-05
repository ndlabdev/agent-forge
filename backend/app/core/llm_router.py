import logging
from collections.abc import AsyncIterator

from app.core.providers import LLMResponse, StreamEvent, get_adapter
from app.tools.base import Tool

logger = logging.getLogger(__name__)

# ── Anthropic models ──────────────────────────────────────────
HAIKU = "claude-haiku-4-5-20251001"
SONNET = "claude-sonnet-4-6"
OPUS = "claude-opus-4-6"

# ── OpenAI models ─────────────────────────────────────────────
GPT4O_MINI = "gpt-4o-mini"
GPT4O = "gpt-4o"
O3 = "o3"

# ── Google models ─────────────────────────────────────────────
GEMINI_FLASH = "gemini-2.0-flash"
GEMINI_PRO = "gemini-2.5-pro"

# ── Provider mapping ─────────────────────────────────────────
MODEL_PROVIDER: dict[str, str] = {
    HAIKU: "anthropic",
    SONNET: "anthropic",
    OPUS: "anthropic",
    GPT4O_MINI: "openai",
    GPT4O: "openai",
    O3: "openai",
    GEMINI_FLASH: "google",
    GEMINI_PRO: "google",
}

# ── Credit cost per model ────────────────────────────────────
MODEL_CREDIT_COST: dict[str, int] = {
    HAIKU: 1,
    SONNET: 3,
    OPUS: 15,
    GPT4O_MINI: 1,
    GPT4O: 3,
    O3: 15,
    GEMINI_FLASH: 1,
    GEMINI_PRO: 3,
}

# ── Cost estimation ($ per 1M tokens) ────────────────────────
MODEL_PRICING: dict[str, tuple[float, float]] = {
    HAIKU: (0.80, 4.00),
    SONNET: (3.00, 15.00),
    OPUS: (15.00, 75.00),
    GPT4O_MINI: (0.15, 0.60),
    GPT4O: (2.50, 10.00),
    O3: (10.00, 40.00),
    GEMINI_FLASH: (0.10, 0.40),
    GEMINI_PRO: (1.25, 10.00),
}

# ── Concurrent run limits per tier ───────────────────────────
TIER_CONCURRENT_LIMITS: dict[str, int] = {
    "free": 3,
    "pro": 10,
    "business": 100,
}

# ── 1-credit models (available to free tier) ─────────────────
_CHEAP_MODELS = {HAIKU, GPT4O_MINI, GEMINI_FLASH}


def get_provider(model: str) -> str:
    """Return provider name for a model ID."""
    provider = MODEL_PROVIDER.get(model)
    if not provider:
        raise ValueError(f"Unknown model: {model}")
    return provider


def get_credit_cost(model: str) -> int:
    """Return credit cost for a model. Defaults to 1 for unknown models."""
    return MODEL_CREDIT_COST.get(model, 1)


def get_concurrent_limit(tier: str) -> int:
    """Return max concurrent runs for a tier."""
    return TIER_CONCURRENT_LIMITS.get(tier, 3)


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """Approximate cost in USD based on public pricing."""
    in_price, out_price = MODEL_PRICING.get(model, (3.00, 15.00))
    return (input_tokens * in_price + output_tokens * out_price) / 1_000_000


# ── Heuristic thresholds for auto model selection ────────────
_COMPLEX_KEYWORDS = {"analyze", "research", "compare", "summarize", "write", "generate", "create"}
_COMPLEX_TASK_LEN = 500


def select_model(tier: str, agent_model_preference: str, task: str) -> str:
    """Select LLM model based on user tier + agent config + task complexity."""
    if agent_model_preference not in ("auto", ""):
        # Enforce tier restrictions — free users can only use 1-credit models
        if tier == "free" and agent_model_preference not in _CHEAP_MODELS:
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
