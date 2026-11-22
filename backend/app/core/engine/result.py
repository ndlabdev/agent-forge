"""What AgentEngine.run returns."""
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class EngineResult:
    """Structured return value from AgentEngine.run()."""
    result: str
    steps: list[dict[str, Any]]
    total_tokens: int
    total_cost: float
    model_used: str
    attachments: list[dict[str, Any]] = field(default_factory=list)
    # Knowledge sources the final answer cites (public view, citation order).
    sources: list[dict[str, Any]] = field(default_factory=list)
    # Embedding / rerank calls made for this run (platform cost, not billed).
    retrieval_usage: dict[str, Any] | None = None
    # The parsed answer when the agent has an output schema (result is its JSON text).
    output: Any = None
    # What the agent's guardrails found (kinds and counts, never the text).
    guardrail_events: list[dict[str, Any]] = field(default_factory=list)
