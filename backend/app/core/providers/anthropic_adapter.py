import collections
import hashlib
import logging
import threading
from collections.abc import AsyncIterator

import anthropic

from app.config import get_settings
from app.core.circuit_breaker import circuit_breaker
from app.core.providers.base import LLMResponse, ProviderAdapter, StreamEvent, ToolCall
from app.tools.base import Tool

logger = logging.getLogger(__name__)

# anthropic >= 1.x/3.x runs on httpx2 — use the SDK's own Timeout, not httpx's.
_LLM_TIMEOUT = anthropic.Timeout(connect=10.0, read=90.0, write=10.0, pool=10.0)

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


# ── Prompt caching ───────────────────────────────────────────
# The prompt prefix is ordered tools → system → messages. We set two cache
# breakpoints (the API allows 4):
#   1. end of the system prompt — caches tools + system across steps and runs
#   2. last block of the final message — caches the whole conversation so far,
#      so each agent-loop step re-reads the previous step's prefix from cache
# Prompts shorter than the model's minimum cacheable length are simply not
# cached (no error), so marking them is always safe.


def _cache_control() -> dict:
    # Fresh dict per use so no request ever shares a mutable object with another.
    return {"type": "ephemeral"}


def _system_with_cache(system_prompt: str) -> str | list[dict]:
    if not system_prompt:
        # Empty text blocks are rejected by the API — leave the value as-is.
        return system_prompt
    return [{"type": "text", "text": system_prompt, "cache_control": _cache_control()}]


def _messages_with_cache(messages: list[dict]) -> list[dict]:
    """Return *messages* with a cache breakpoint on the final message's last block.

    Never mutates the caller's list or dicts: the engine reuses its history
    across steps, and markers accumulating there would exceed the API's limit
    of 4 breakpoints per request.
    """
    if not messages:
        return messages
    last = messages[-1]
    content = last.get("content")
    if isinstance(content, str):
        if not content:
            return messages
        new_content = [{"type": "text", "text": content, "cache_control": _cache_control()}]
    elif isinstance(content, list) and content and isinstance(content[-1], dict):
        block = content[-1]
        if block.get("type") == "text" and not block.get("text"):
            return messages
        new_content = [*content[:-1], {**block, "cache_control": _cache_control()}]
    else:
        # SDK block objects (raw assistant content) or unknown shapes — skip
        # the breakpoint rather than risk an invalid request.
        return messages
    return [*messages[:-1], {**last, "content": new_content}]


def _usage_tokens(usage) -> tuple[int, int, int, int]:
    """Return (input_total, output, cache_read, cache_write) from an Anthropic usage.

    Anthropic's `input_tokens` excludes cached tokens, so they are added back
    to keep `input_tokens` meaning "total prompt tokens" across providers.
    """
    cache_read = getattr(usage, "cache_read_input_tokens", None) or 0
    cache_write = getattr(usage, "cache_creation_input_tokens", None) or 0
    input_total = (usage.input_tokens or 0) + cache_read + cache_write
    return input_total, usage.output_tokens or 0, cache_read, cache_write


def _search_result_blocks(results: list[dict]) -> list[dict]:
    """Knowledge passages as search_result blocks → Claude cites them natively
    (search_result_location citations carrying our source id)."""
    from app.core.citations import CITATION_INSTRUCTION

    blocks: list[dict] = [{"type": "text", "text": CITATION_INSTRUCTION}]
    for r in results:
        blocks.append({
            "type": "search_result",
            "source": r["id"],
            "title": r["title"],
            "content": [{"type": "text", "text": r["content"] or " "}],
            # Must be the same for every search result in a request.
            "citations": {"enabled": True},
        })
    return blocks


def _text_and_citations(blocks) -> tuple[str, list[str]]:
    """Answer text plus cited source ids.

    With citations Claude splits the answer into several text blocks (one per
    cited span), so they are joined without separators and each cited span
    gets inline `[S#]` markers — the same shape other providers produce.
    """
    parts: list[str] = []
    cited: list[str] = []
    any_cited = False
    for block in blocks:
        if getattr(block, "type", None) != "text":
            continue
        text = getattr(block, "text", "") or ""
        ids: list[str] = []
        for citation in getattr(block, "citations", None) or []:
            if getattr(citation, "type", None) == "search_result_location":
                source = getattr(citation, "source", None)
                if source and source not in ids:
                    ids.append(source)
        if ids:
            any_cited = True
            text = text.rstrip() + " " + "".join(f"[{i}]" for i in ids)
            cited.extend(i for i in ids if i not in cited)
        parts.append(text)
    return ("" if any_cited else "\n").join(parts), cited


class AnthropicAdapter(ProviderAdapter):
    def _build_request(
        self,
        model: str,
        system_prompt: str,
        messages: list[dict],
        tools: list[Tool] | None,
        max_tokens: int,
        output_schema: dict | None = None,
    ) -> dict:
        kwargs: dict = {
            "model": model,
            "max_tokens": max_tokens,
            "system": _system_with_cache(system_prompt),
            "messages": _messages_with_cache(messages),
        }
        if tools:
            tool_schemas = [self._format_tool_schema(t) for t in tools]
            if not system_prompt:
                # No system block to carry breakpoint 1 — put it on the last
                # tool instead so the tool definitions are still cached.
                tool_schemas[-1] = {**tool_schemas[-1], "cache_control": _cache_control()}
            kwargs["tools"] = tool_schemas
            kwargs["tool_choice"] = {"type": "auto"}
        if output_schema and output_schema.get("anthropic"):
            kwargs["output_config"] = {"format": {"type": "json_schema", "schema": output_schema["anthropic"]}}
        return kwargs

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
        kwargs = self._build_request(model, system_prompt, messages, tools, max_tokens, output_schema)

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
        text, citations = _text_and_citations(response.content)

        # Extract tool calls
        tool_calls = [
            ToolCall(id=b.id, name=b.name, input=b.input)
            for b in response.content
            if b.type == "tool_use"
        ]

        # Map stop reason to the unified set; "refusal" (Claude 5.x safety
        # classifiers) is kept so the engine can fail the run instead of
        # returning an empty answer as a success.
        stop_reason = response.stop_reason or "end_turn"
        if stop_reason not in ("end_turn", "tool_use", "max_tokens", "refusal"):
            stop_reason = "end_turn"

        input_tokens, output_tokens, cache_read, cache_write = _usage_tokens(response.usage)
        return LLMResponse(
            text=text,
            tool_calls=tool_calls,
            stop_reason=stop_reason,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_read_tokens=cache_read,
            cache_write_tokens=cache_write,
            citations=citations,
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
        kwargs = self._build_request(model, system_prompt, messages, tools, max_tokens, output_schema)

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
        text, citations = _text_and_citations(response.content)
        tool_calls = [
            ToolCall(id=b.id, name=b.name, input=b.input)
            for b in response.content
            if b.type == "tool_use"
        ]
        stop_reason = response.stop_reason or "end_turn"
        if stop_reason not in ("end_turn", "tool_use", "max_tokens", "refusal"):
            stop_reason = "end_turn"

        input_tokens, output_tokens, cache_read, cache_write = _usage_tokens(response.usage)
        llm_response = LLMResponse(
            text=text,
            tool_calls=tool_calls,
            stop_reason=stop_reason,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_read_tokens=cache_read,
            cache_write_tokens=cache_write,
            citations=citations,
            raw_response=response,
        )
        if response_holder is not None:
            response_holder.append(llm_response)

    def format_tool_results(self, tool_calls_with_results: list[dict]) -> list[dict]:
        tool_results = [
            {
                "type": "tool_result",
                "tool_use_id": tc["id"],
                "content": _search_result_blocks(tc["search_results"]) if tc.get("search_results") else tc["result"],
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
