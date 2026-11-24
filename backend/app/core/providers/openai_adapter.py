import collections
import hashlib
import json
import logging
import threading
from collections.abc import AsyncIterator

import openai

from app.config import get_settings
from app.core.circuit_breaker import circuit_breaker
from app.core.providers import openai_responses as responses_api
from app.core.providers.base import LLMResponse, ProviderAdapter, StreamEvent, ToolCall
from app.tools.base import Tool

logger = logging.getLogger(__name__)

# openai >= 1.x/3.x runs on httpx2 — use the SDK's own Timeout, not httpx's.
_LLM_TIMEOUT = openai.Timeout(connect=10.0, read=90.0, write=10.0, pool=10.0)

settings = get_settings()

_client: openai.AsyncOpenAI | None = None
_client_lock = threading.Lock()


def _get_client() -> openai.AsyncOpenAI:
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                if not settings.OPENAI_API_KEY:
                    raise ValueError("OPENAI_API_KEY is not configured")
                _client = openai.AsyncOpenAI(
                    api_key=settings.OPENAI_API_KEY, timeout=_LLM_TIMEOUT,
                )
    return _client


_byok_clients: collections.OrderedDict[str, openai.AsyncOpenAI] = collections.OrderedDict()
_byok_lock = threading.Lock()
_BYOK_MAX_CLIENTS = 128


def _get_byok_client(key_hash: str, api_key: str) -> openai.AsyncOpenAI:
    with _byok_lock:
        if key_hash in _byok_clients:
            _byok_clients.move_to_end(key_hash)
            return _byok_clients[key_hash]
        if len(_byok_clients) >= _BYOK_MAX_CLIENTS:
            _byok_clients.popitem(last=False)
        client = openai.AsyncOpenAI(api_key=api_key, timeout=_LLM_TIMEOUT)
        _byok_clients[key_hash] = client
        return client


# Map OpenAI finish reasons to our unified stop reasons
_STOP_REASON_MAP = {
    "stop": "end_turn",
    "tool_calls": "tool_use",
    "length": "max_tokens",
    "content_filter": "end_turn",
}


def _cached_prompt_tokens(usage) -> int:
    """Prompt tokens served from OpenAI's automatic prompt cache.

    Already included in `prompt_tokens` — returned separately only so the
    cached portion can be billed at the discounted rate.
    """
    details = getattr(usage, "prompt_tokens_details", None)
    return (getattr(details, "cached_tokens", None) or 0) if details else 0


def _convert_content_for_openai(content):
    """Convert Anthropic-style content (str or list of blocks) to OpenAI format."""
    if not isinstance(content, list):
        return content
    out: list[dict] = []
    for block in content:
        if not isinstance(block, dict):
            continue
        btype = block.get("type")
        if btype == "text":
            out.append({"type": "text", "text": block.get("text", "")})
        elif btype == "image":
            src = block.get("source") or {}
            if src.get("type") == "base64":
                data_url = f"data:{src.get('media_type', 'image/png')};base64,{src.get('data', '')}"
                out.append({"type": "image_url", "image_url": {"url": data_url}})
            elif src.get("type") == "url":
                out.append({"type": "image_url", "image_url": {"url": src.get("url", "")}})
    return out


def _normalize_messages_for_openai(messages: list[dict]) -> list[dict]:
    """Return new message list with content blocks remapped to OpenAI shape."""
    normalized: list[dict] = []
    for msg in messages:
        if responses_api.ITEMS_KEY in msg:  # Responses-only: not sent to chat completions
            msg = {k: v for k, v in msg.items() if k != responses_api.ITEMS_KEY}
        if isinstance(msg.get("content"), list):
            normalized.append({**msg, "content": _convert_content_for_openai(msg["content"])})
        else:
            normalized.append(msg)
    return normalized



# Chat models that still take max_tokens. Every model since (GPT-5, GPT-6,
# the o-series) rejects it with a 400 "Use 'max_completion_tokens' instead" —
# seen live for GPT-5.x and GPT-6.x — so a new model gets the new name.
_LEGACY_TOKEN_PARAM = ("gpt-3.5", "gpt-4")


def _token_param(model: str) -> str:
    """The output cap's parameter name."""
    return "max_tokens" if model.startswith(_LEGACY_TOKEN_PARAM) else "max_completion_tokens"

def _client_for(api_key: str | None) -> tuple[openai.AsyncOpenAI, str]:
    """The client to call with, and its circuit-breaker key."""
    if api_key:
        key_hash = hashlib.sha256(api_key.encode()).hexdigest()[:16]
        return _get_byok_client(key_hash, api_key), f"openai:{key_hash}"
    return _get_client(), "openai"


class OpenAIAdapter(ProviderAdapter):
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
        if responses_api.uses_responses(model):
            return await self._call_responses(model, system_prompt, messages, tools, max_tokens, api_key, output_schema)
        # Build OpenAI-format messages with system prompt first
        # o-series models use "developer" role instead of "system"
        system_role = "developer" if model.startswith("o") else "system"
        oai_messages = [{"role": system_role, "content": system_prompt}]
        oai_messages.extend(_normalize_messages_for_openai(messages))

        token_param = _token_param(model)
        kwargs: dict = {
            "model": model,
            token_param: max_tokens,
            "messages": oai_messages,
        }

        if tools:
            kwargs["tools"] = [self._format_tool_schema(t) for t in tools]
            kwargs["tool_choice"] = "auto"
        if output_schema and output_schema.get("openai"):
            kwargs["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "agent_output", "schema": output_schema["openai"], "strict": bool(output_schema.get("strict")),
            }}

        if api_key:
            key_hash = hashlib.sha256(api_key.encode()).hexdigest()[:16]
            client = _get_byok_client(key_hash, api_key)
            cb_key = f"openai:{key_hash}"
        else:
            client = _get_client()
            cb_key = "openai"

        import time as _time
        from app.core.metrics import llm_request_duration_seconds, llm_requests_total
        _llm_start = _time.monotonic()
        try:
            async with circuit_breaker(cb_key):
                response = await client.chat.completions.create(**kwargs)
            llm_requests_total.labels("openai", model, "success").inc()
        except Exception:
            llm_requests_total.labels("openai", model, "error").inc()
            raise
        finally:
            llm_request_duration_seconds.labels("openai", model).observe(_time.monotonic() - _llm_start)
        choice = response.choices[0]
        message = choice.message

        # Extract text
        text = message.content or ""

        # Extract tool calls
        tool_calls = []
        if message.tool_calls:
            for tc in message.tool_calls:
                tool_calls.append(ToolCall(
                    id=tc.id,
                    name=tc.function.name,
                    input=json.loads(tc.function.arguments),
                ))

        # Map stop reason
        stop_reason = _STOP_REASON_MAP.get(choice.finish_reason, "end_turn")

        return LLMResponse(
            text=text,
            tool_calls=tool_calls,
            stop_reason=stop_reason,
            input_tokens=response.usage.prompt_tokens if response.usage else 0,
            output_tokens=response.usage.completion_tokens if response.usage else 0,
            cache_read_tokens=_cached_prompt_tokens(response.usage) if response.usage else 0,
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
        output_schema: dict | None = None,
    ) -> AsyncIterator[StreamEvent]:
        if responses_api.uses_responses(model):
            async for event in self._stream_responses(
                model, system_prompt, messages, tools, max_tokens, api_key, response_holder, output_schema,
            ):
                yield event
            return
        system_role = "developer" if model.startswith("o") else "system"
        oai_messages = [{"role": system_role, "content": system_prompt}]
        oai_messages.extend(_normalize_messages_for_openai(messages))

        token_param = _token_param(model)
        kwargs: dict = {
            "model": model,
            token_param: max_tokens,
            "messages": oai_messages,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if tools:
            kwargs["tools"] = [self._format_tool_schema(t) for t in tools]
            kwargs["tool_choice"] = "auto"
        if output_schema and output_schema.get("openai"):
            kwargs["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "agent_output", "schema": output_schema["openai"], "strict": bool(output_schema.get("strict")),
            }}

        if api_key:
            key_hash = hashlib.sha256(api_key.encode()).hexdigest()[:16]
            client = _get_byok_client(key_hash, api_key)
            cb_key = f"openai:{key_hash}"
        else:
            client = _get_client()
            cb_key = "openai"

        await circuit_breaker._before(cb_key)
        try:
            stream = await client.chat.completions.create(**kwargs)
        except Exception:
            await circuit_breaker.record_failure(cb_key)
            raise

        text_parts: list[str] = []
        tool_calls_acc: dict[int, dict] = {}
        finish_reason = None
        input_tokens = 0
        output_tokens = 0
        cache_read_tokens = 0

        try:
            async for chunk in stream:
                if chunk.usage:
                    input_tokens = chunk.usage.prompt_tokens or 0
                    output_tokens = chunk.usage.completion_tokens or 0
                    cache_read_tokens = _cached_prompt_tokens(chunk.usage)

                if not chunk.choices:
                    continue

                delta = chunk.choices[0].delta
                if chunk.choices[0].finish_reason:
                    finish_reason = chunk.choices[0].finish_reason

                if delta.content:
                    text_parts.append(delta.content)
                    yield StreamEvent(type="text_delta", text=delta.content)

                if delta.tool_calls:
                    for tc_delta in delta.tool_calls:
                        idx = tc_delta.index
                        if idx not in tool_calls_acc:
                            tool_calls_acc[idx] = {
                                "id": tc_delta.id or "",
                                "name": "",
                                "arguments": "",
                            }
                        if tc_delta.id:
                            tool_calls_acc[idx]["id"] = tc_delta.id
                        if tc_delta.function:
                            if tc_delta.function.name:
                                tool_calls_acc[idx]["name"] = tc_delta.function.name
                            if tc_delta.function.arguments:
                                tool_calls_acc[idx]["arguments"] += tc_delta.function.arguments
        except Exception:
            await circuit_breaker.record_failure(cb_key)
            raise

        await circuit_breaker.record_success(cb_key)

        # Build LLMResponse from accumulated data
        text = "".join(text_parts)
        tool_calls = [
            ToolCall(
                id=tc["id"],
                name=tc["name"],
                input=json.loads(tc["arguments"]) if tc["arguments"] else {},
            )
            for tc in sorted(tool_calls_acc.values(), key=lambda x: x["id"])
        ]
        stop_reason = _STOP_REASON_MAP.get(finish_reason, "end_turn") if finish_reason else "end_turn"

        llm_response = LLMResponse(
            text=text,
            tool_calls=tool_calls,
            stop_reason=stop_reason,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_read_tokens=cache_read_tokens,
            raw_response=None,
        )
        if response_holder is not None:
            response_holder.append(llm_response)

    async def _call_responses(
        self, model: str, system_prompt: str, messages: list[dict], tools: list[Tool] | None,
        max_tokens: int, api_key: str | None, output_schema: dict | None,
    ) -> LLMResponse:
        kwargs = responses_api.request(model, system_prompt, messages, tools, max_tokens, output_schema)
        client, cb_key = _client_for(api_key)
        import time as _time
        from app.core.metrics import llm_request_duration_seconds, llm_requests_total
        started = _time.monotonic()
        try:
            async with circuit_breaker(cb_key):
                response = await client.responses.create(**kwargs)
            llm_requests_total.labels("openai", model, "success").inc()
        except Exception:
            llm_requests_total.labels("openai", model, "error").inc()
            raise
        finally:
            llm_request_duration_seconds.labels("openai", model).observe(_time.monotonic() - started)
        if getattr(response, "status", None) == "failed":
            raise RuntimeError(f"OpenAI response failed: {getattr(response, 'error', None)}")
        return responses_api.parse(response)

    async def _stream_responses(
        self, model: str, system_prompt: str, messages: list[dict], tools: list[Tool] | None,
        max_tokens: int, api_key: str | None, response_holder: list[LLMResponse] | None,
        output_schema: dict | None,
    ) -> AsyncIterator[StreamEvent]:
        kwargs = responses_api.request(model, system_prompt, messages, tools, max_tokens, output_schema)
        client, cb_key = _client_for(api_key)
        await circuit_breaker._before(cb_key)
        try:
            stream = await client.responses.create(**kwargs, stream=True)
        except Exception:
            await circuit_breaker.record_failure(cb_key)
            raise
        final = None
        try:
            async for event in stream:
                kind = getattr(event, "type", "")
                if kind == "response.output_text.delta":
                    if event.delta:
                        yield StreamEvent(type="text_delta", text=event.delta)
                elif kind in ("response.completed", "response.incomplete"):
                    final = event.response
                elif kind == "response.failed":
                    raise RuntimeError(f"OpenAI response failed: {getattr(event.response, 'error', None)}")
                elif kind == "error":
                    raise RuntimeError(f"OpenAI stream error: {getattr(event, 'message', '')}")
        except Exception:
            await circuit_breaker.record_failure(cb_key)
            raise
        if final is None:
            await circuit_breaker.record_failure(cb_key)
            raise RuntimeError("OpenAI stream ended without a final response")
        await circuit_breaker.record_success(cb_key)
        if response_holder is not None:
            response_holder.append(responses_api.parse(final))

    def format_tool_results(self, tool_calls_with_results: list[dict]) -> list[dict]:
        # OpenAI expects tool results as separate messages with role "tool"
        return [
            {
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": tc["result"] if not tc["is_error"] else f"Error: {tc['result']}",
            }
            for tc in tool_calls_with_results
        ]

    def format_assistant_message(self, response: LLMResponse) -> dict:
        if responses_api.is_responses_result(response.raw_response):
            return responses_api.assistant_message(response)
        msg: dict = {"role": "assistant"}

        # Streaming path: raw_response is None, build from LLMResponse fields
        if response.raw_response is None:
            msg["content"] = response.text if response.text else None
            if response.tool_calls:
                msg["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.name,
                            "arguments": json.dumps(tc.input),
                        },
                    }
                    for tc in response.tool_calls
                ]
            return msg

        # Non-streaming path: use raw SDK response
        choice = response.raw_response.choices[0]
        msg["content"] = choice.message.content
        if choice.message.tool_calls:
            msg["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in choice.message.tool_calls
            ]
        return msg

    def _format_tool_schema(self, tool: Tool) -> dict:
        return {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.input_schema,
            },
        }
