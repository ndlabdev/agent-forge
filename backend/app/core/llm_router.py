import anthropic

from app.config import get_settings

settings = get_settings()

# Model IDs
HAIKU = "claude-haiku-4-5-20251001"
SONNET = "claude-sonnet-4-6"
MOCK = "mock"

# Heuristic thresholds
_COMPLEX_KEYWORDS = {"analyze", "research", "compare", "summarize", "write", "generate", "create"}
_COMPLEX_TASK_LEN = 500  # chars


def select_model(tier: str, agent_model_preference: str, task: str) -> str:
    """Select LLM model based on user tier + agent config + task complexity."""
    if settings.MOCK_LLM:
        return MOCK

    if agent_model_preference not in ("auto", ""):
        return agent_model_preference

    # Free tier always gets cheapest model
    if tier == "free":
        return HAIKU

    # Simple heuristic for paid tiers
    task_lower = task.lower()
    is_complex = len(task) > _COMPLEX_TASK_LEN or any(kw in task_lower for kw in _COMPLEX_KEYWORDS)
    return SONNET if is_complex else HAIKU


async def call_llm(
    model: str,
    system_prompt: str,
    messages: list[dict],
    tools: list[dict] | None = None,
    max_tokens: int = 4096,
) -> anthropic.types.Message:
    """Call Anthropic API and return the raw Message object."""
    if model == MOCK:
        return _mock_response(messages)

    client = anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)
    kwargs: dict = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system_prompt,
        "messages": messages,
    }
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = {"type": "auto"}

    return await client.messages.create(**kwargs)


def _mock_response(messages: list[dict]) -> anthropic.types.Message:
    """Return a fake Message object without calling the API."""
    task = messages[-1]["content"] if messages else ""
    fake_text = f"[MOCK] Received task: {task[:100]}"

    return anthropic.types.Message(
        id="mock-msg-000",
        type="message",
        role="assistant",
        model=MOCK,
        content=[anthropic.types.TextBlock(type="text", text=fake_text)],
        stop_reason="end_turn",
        stop_sequence=None,
        usage=anthropic.types.Usage(input_tokens=10, output_tokens=20),
    )
