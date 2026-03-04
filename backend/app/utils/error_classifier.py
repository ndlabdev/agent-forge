"""Classify agent run error messages into categories for analytics."""

_PATTERNS: list[tuple[str, list[str]]] = [
    ("timeout", ["timeout", "timed out", "asyncio.timeouterror"]),
    ("budget_exceeded", ["budget limit exceeded", "insufficient credits"]),
    ("step_limit", ["max steps", "max_tool_calls", "exceeded max"]),
    ("rate_limit", ["rate limit", "ratelimit", "429", "too many requests"]),
    ("tool_error", ["unknown tool", "tool execution failed"]),
]


def classify_error(msg: str | None) -> str:
    """Classify an error message into a category.

    Returns one of: timeout, budget_exceeded, step_limit, rate_limit, tool_error, other.
    """
    if not msg:
        return "other"
    lower = msg.lower()
    for category, keywords in _PATTERNS:
        if any(kw in lower for kw in keywords):
            return category
    return "other"
