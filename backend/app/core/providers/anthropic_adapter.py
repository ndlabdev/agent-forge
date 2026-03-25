import collections
import hashlib
import logging
import threading
from collections.abc import AsyncIterator

import anthropic
import httpx

from app.config import get_settings
from app.core.circuit_breaker import circuit_breaker
from app.core.providers.base import LLMResponse, ProviderAdapter, StreamEvent, ToolCall
from app.tools.base import Tool

logger = logging.getLogger(__name__)

_LLM_TIMEOUT = httpx.Timeout(connect=10.0, read=90.0, write=10.0, pool=10.0)

settings = get_settings()

_client: anthropic.AsyncAnthropic | None = None
_client_lock = threading.Lock()


def _get_client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                if not settings.ANTHROPIC_API_KEY:
                    raise ValueError("ANTHROPIC_API_KEY is not configured")
                _client = anthropic.AsyncAnthropic(
                    api_key=settings.ANTHROPIC_API_KEY, timeout=_LLM_TIMEOUT,
                )
    return _client


_byok_clients: collections.OrderedDict[str, anthropic.AsyncAnthropic] = collections.OrderedDict()
_byok_lock = threading.Lock()
_BYOK_MAX_CLIENTS = 128


def _get_byok_client(key_hash: str, api_key: str) -> anthropic.AsyncAnthropic:
    with _byok_lock:
        if key_hash in _byok_clients:
            _byok_clients.move_to_end(key_hash)
            return _byok_clients[key_hash]
        if len(_byok_clients) >= _BYOK_MAX_CLIENTS:
            _byok_clients.popitem(last=False)
        client = anthropic.AsyncAnthropic(api_key=api_key, timeout=_LLM_TIMEOUT)
        _byok_clients[key_hash] = client
        return client


class AnthropicAdapter(ProviderAdapter):
    async def call(
        self,
        model: str,
        system_prompt: str,
        messages: list[dict],
        tools: list[Tool] | None = None,
        max_tokens: int = 4096,
        api_key: str | None = None,
    ) -> LLMResponse:
        kwargs: dict = {
            "model": model,
            "max_tokens": max_tokens,
            "system": system_prompt,
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = [self._format_tool_schema(t) for t in tools]
            kwargs["tool_choice"] = {"type": "auto"}

        if api_key:
            key_hash = hashlib.sha256(api_key.encode()).hexdigest()[:16]
            client = _get_byok_client(key_hash, api_key)
            cb_key = f"anthropic:{key_hash}"
        else:
            client = _get_client()
            cb_key = "anthropic"

        import time as _time
        from app.core.metrics import llm_request_duration_seconds, llm_requests_total
        _llm_start = _time.monotonic()
        try:
            async with circuit_breaker(cb_key):
                response = await client.messages.create(**kwargs)
            llm_requests_total.labels("anthropic", model, "success").inc()
        except Exception:
            llm_requests_total.labels("anthropic", model, "error").inc()
            raise
        finally:
            llm_request_duration_seconds.labels("anthropic", model).observe(_time.monotonic() - _llm_start)

        # Extract text
        text_parts = [b.text for b in response.content if hasattr(b, "text")]
        text = "\n".join(text_parts)

        # Extract tool calls
        tool_calls = [
            ToolCall(id=b.id, name=b.name, input=b.input)
            for b in response.content
            if b.type == "tool_use"
        ]

        # Map stop reason
        stop_reason = response.stop_reason
        if stop_reason == "end_turn":
            stop_reason = "end_turn"
        elif stop_reason == "tool_use":
            stop_reason = "tool_use"
        elif stop_reason == "max_tokens":
            stop_reason = "max_tokens"

        return LLMResponse(
            text=text,
            tool_calls=tool_calls,
            stop_reason=stop_reason,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            raw_response=response,
        )

    async def stream(
        self,
        model: str,
        system_prompt: str,
        messages: list[dict],
        tools: list[Tool] | None = None,
        max_tokens: int = 4096,
        api_key: str | None = None,
        response_holder: list[LLMResponse] | None = None,
    ) -> AsyncIterator[StreamEvent]:
        kwargs: dict = {
            "model": model,
            "max_tokens": max_tokens,
            "system": system_prompt,
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = [self._format_tool_schema(t) for t in tools]
            kwargs["tool_choice"] = {"type": "auto"}

        if api_key:
            key_hash = hashlib.sha256(api_key.encode()).hexdigest()[:16]
            client = _get_byok_client(key_hash, api_key)
            cb_key = f"anthropic:{key_hash}"
        else:
            client = _get_client()
            cb_key = "anthropic"

        await circuit_breaker._before(cb_key)
        try:
            async with client.messages.stream(**kwargs) as stream:
                async for text in stream.text_stream:
                    yield StreamEvent(type="text_delta", text=text)

                response = await stream.get_final_message()
        except Exception:
            await circuit_breaker.record_failure(cb_key)
            raise
        await circuit_breaker.record_success(cb_key)

        # Build LLMResponse from final message
        text_parts = [b.text for b in response.content if hasattr(b, "text")]
        text = "\n".join(text_parts)
        tool_calls = [
            ToolCall(id=b.id, name=b.name, input=b.input)
            for b in response.content
            if b.type == "tool_use"
        ]
        stop_reason = response.stop_reason or "end_turn"
        if stop_reason not in ("end_turn", "tool_use", "max_tokens"):
            stop_reason = "end_turn"

        llm_response = LLMResponse(
            text=text,
            tool_calls=tool_calls,
            stop_reason=stop_reason,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            raw_response=response,
        )
        if response_holder is not None:
            response_holder.append(llm_response)

    def format_tool_results(self, tool_calls_with_results: list[dict]) -> list[dict]:
        tool_results = [
            {
                "type": "tool_result",
                "tool_use_id": tc["id"],
                "content": tc["result"],
                "is_error": tc["is_error"],
            }
            for tc in tool_calls_with_results
        ]
        return [{"role": "user", "content": tool_results}]

    def format_assistant_message(self, response: LLMResponse) -> dict:
        return {"role": "assistant", "content": response.raw_response.content}

    def _format_tool_schema(self, tool: Tool) -> dict:
        return {
            "name": tool.name,
            "description": tool.description,
            "input_schema": tool.input_schema,
        }
