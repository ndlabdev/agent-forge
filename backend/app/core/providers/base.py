from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from app.tools.base import Tool


@dataclass
class StreamEvent:
    type: str  # "text_delta" | "done"
    text: str = ""


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict


@dataclass
class LLMResponse:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    stop_reason: str = "end_turn"  # "end_turn" | "tool_use" | "max_tokens" | "refusal"
    # Total prompt tokens INCLUDING any served from / written to the prompt
    # cache — normalized across providers (Anthropic reports cache tokens
    # separately; OpenAI/Gemini already include them). The cache counts below
    # are subsets of this number, used to price the cached portion.
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    # Knowledge source ids the answer cites natively (Claude search_result
    # citations). Provider-neutral `[S#]` markers are parsed from `text`.
    citations: list[str] = field(default_factory=list)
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
        output_schema: dict | None = None,
    ) -> LLMResponse:
        """Call the LLM and return a unified response.

        output_schema: structured.native_param() — ask the provider to make
        the text answer a JSON object matching the schema."""

    @abstractmethod
    def format_tool_results(
        self, tool_calls_with_results: list[dict],
    ) -> list[dict]:
        """Format tool results as message(s) for the next LLM turn.
        Returns a list of messages to extend onto the conversation."""

    @abstractmethod
    def format_assistant_message(self, response: LLMResponse) -> dict:
        """Format assistant response for message history."""

    async def stream(
        self,
        model: str,
        system_prompt: str,
        messages: list[dict],
        tools: list[Tool] | None = None,
        max_tokens: int = 4096,
        api_key: str | None = None,
        response_holder: list["LLMResponse"] | None = None,
        output_schema: dict | None = None,
    ) -> AsyncIterator[StreamEvent]:
        """Stream LLM response as text_delta events.
        Default fallback: call() and yield single chunk.
        The final LLMResponse is appended to response_holder (avoids shared state on singleton)."""
        response = await self.call(
            model=model,
            system_prompt=system_prompt,
            messages=messages,
            tools=tools,
            max_tokens=max_tokens,
            api_key=api_key,
            output_schema=output_schema,
        )
        if response.text:
            yield StreamEvent(type="text_delta", text=response.text)
        if response_holder is not None:
            response_holder.append(response)
