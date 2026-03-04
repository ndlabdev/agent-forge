from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from app.tools.base import Tool


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict


@dataclass
class LLMResponse:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    stop_reason: str = "end_turn"  # "end_turn" | "tool_use" | "max_tokens"
    input_tokens: int = 0
    output_tokens: int = 0
    raw_response: Any = None  # original SDK response for message threading


class ProviderAdapter(ABC):
    """Abstract base for LLM provider adapters. All providers must implement this."""

    @abstractmethod
    async def call(
        self,
        model: str,
        system_prompt: str,
        messages: list[dict],
        tools: list[Tool] | None = None,
        max_tokens: int = 4096,
        api_key: str | None = None,
    ) -> LLMResponse:
        """Call the LLM and return a unified response."""

    @abstractmethod
    def format_tool_results(
        self, tool_calls_with_results: list[dict],
    ) -> list[dict]:
        """Format tool results as message(s) for the next LLM turn.
        Returns a list of messages to extend onto the conversation."""

    @abstractmethod
    def format_assistant_message(self, response: LLMResponse) -> dict:
        """Format assistant response for message history."""
