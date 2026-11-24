"""OpenAI's Responses API (/v1/responses), for the models that need it.

GPT-6 takes function tools on /v1/chat/completions only with reasoning off,
and GPT-6.2 Sol / Astra not at all (both seen live, 2026-11-23); on
/v1/responses they call tools *and* reason. So GPT-6 runs go here.

Stateless (store=False): nothing is kept at OpenAI between calls. The
conversation stays in the engine's chat-completions shape — what the rest of
the engine reads (context compression looks for role "tool") — and is turned
into Responses input items per call. Each assistant turn also keeps the raw
output items (`_oai_items`: the encrypted reasoning, the function calls, the
message) and they are sent back unchanged, in order, as the docs ask
("include … all output items from each response in the input of the next
request. Keep those items in their original order").
"""
from __future__ import annotations

import json
import logging
from typing import Any

from app.core.providers.base import LLMResponse, ToolCall
from app.tools.base import Tool

logger = logging.getLogger(__name__)

# Models that go through /v1/responses (and newer families as they come).
_RESPONSES_PREFIXES = ("gpt-6", "gpt-7")

# The key on an assistant message holding its raw Responses output items.
ITEMS_KEY = "_oai_items"


def uses_responses(model: str) -> bool:
    return model.startswith(_RESPONSES_PREFIXES)


def _content_parts(content: Any) -> Any:
    """A user message's content as Responses input parts (text and images)."""
    if not isinstance(content, list):
        return content if content is not None else ""
    parts: list[dict] = []
    for block in content:
        if not isinstance(block, dict):
            continue
        kind = block.get("type")
        if kind in ("text", "input_text"):
            parts.append({"type": "input_text", "text": block.get("text", "")})
        elif kind == "image":
            src = block.get("source") or {}
            if src.get("type") == "base64":
                url = f"data:{src.get('media_type', 'image/png')};base64,{src.get('data', '')}"
            elif src.get("type") == "url":
                url = src.get("url", "")
            else:
                continue
            parts.append({"type": "input_image", "image_url": url, "detail": "auto"})
        elif kind == "image_url":  # already in chat-completions shape
            url = (block.get("image_url") or {}).get("url", "")
            if url:
                parts.append({"type": "input_image", "image_url": url, "detail": "auto"})
    return parts


def to_input(messages: list[dict]) -> list[dict]:
    """The engine's messages as Responses input items."""
    items: list[dict] = []
    for msg in messages:
        role = msg.get("role")
        if role == "assistant":
            raw = msg.get(ITEMS_KEY)
            if raw:
                items.extend(raw)  # replayed exactly as returned
                continue
            # A turn not made here (an older chat turn, another model): rebuild it.
            if msg.get("content"):
                items.append({"role": "assistant", "content": msg["content"]})
            for tc in msg.get("tool_calls") or []:
                fn = tc.get("function") or {}
                items.append({"type": "function_call", "call_id": tc["id"], "name": fn.get("name", ""),
                              "arguments": fn.get("arguments") or "{}"})
        elif role == "tool":
            items.append({"type": "function_call_output", "call_id": msg["tool_call_id"],
                          "output": msg.get("content") if isinstance(msg.get("content"), str)
                          else json.dumps(msg.get("content"))})
        elif role in ("user", "system", "developer"):
            items.append({"role": role, "content": _content_parts(msg.get("content"))})
    return items


def tool_schema(tool: Tool) -> dict:
    # strict off, as on chat completions: our schemas don't list every field as required.
    return {"type": "function", "name": tool.name, "description": tool.description,
            "parameters": tool.input_schema, "strict": False}


def request(model: str, system_prompt: str, messages: list[dict], tools: list[Tool] | None,
            max_tokens: int, output_schema: dict | None) -> dict:
    kwargs: dict = {
        "model": model,
        "instructions": system_prompt,
        "input": to_input(messages),
        "max_output_tokens": max_tokens,
        "store": False,
        # Reasoning comes back encrypted, to be sent back on the next call.
        "include": ["reasoning.encrypted_content"],
    }
    if tools:
        kwargs["tools"] = [tool_schema(t) for t in tools]
        kwargs["tool_choice"] = "auto"
    if output_schema and output_schema.get("openai"):
        kwargs["text"] = {"format": {"type": "json_schema", "name": "agent_output",
                                     "schema": output_schema["openai"], "strict": bool(output_schema.get("strict"))}}
    return kwargs


def _get(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _dump(item: Any) -> dict:
    if isinstance(item, dict):
        return item
    return item.model_dump(exclude_none=True, mode="json")


def parse(response: Any) -> LLMResponse:
    """A Responses result as the engine's LLMResponse."""
    text_parts: list[str] = []
    tool_calls: list[ToolCall] = []
    refused = False
    for item in _get(response, "output") or []:
        kind = _get(item, "type")
        if kind == "message":
            for part in _get(item, "content") or []:
                ptype = _get(part, "type")
                if ptype == "output_text":
                    text_parts.append(_get(part, "text") or "")
                elif ptype == "refusal":
                    refused = True
                    text_parts.append(_get(part, "refusal") or "")
        elif kind == "function_call":
            args = _get(item, "arguments") or "{}"
            try:
                parsed = json.loads(args)
            except json.JSONDecodeError:
                logger.warning("responses_bad_arguments name=%s", _get(item, "name"))
                parsed = {}
            tool_calls.append(ToolCall(id=_get(item, "call_id"), name=_get(item, "name"), input=parsed))

    status = _get(response, "status")
    reason = _get(_get(response, "incomplete_details"), "reason")
    if refused or reason == "content_filter":
        stop = "refusal"
    elif tool_calls:
        stop = "tool_use"
    elif status == "incomplete" and reason == "max_output_tokens":
        stop = "max_tokens"
    else:
        stop = "end_turn"

    usage = _get(response, "usage")
    cached = _get(_get(usage, "input_tokens_details"), "cached_tokens") or 0
    return LLMResponse(
        text="".join(text_parts), tool_calls=tool_calls, stop_reason=stop,
        input_tokens=_get(usage, "input_tokens") or 0, output_tokens=_get(usage, "output_tokens") or 0,
        cache_read_tokens=cached, raw_response=response,
    )


def assistant_message(response: LLMResponse) -> dict:
    """The turn for the engine's history: chat-completions shape (what the
    engine reads) plus the raw output items (what the next call sends back)."""
    msg: dict = {"role": "assistant", "content": response.text or None}
    if response.tool_calls:
        msg["tool_calls"] = [
            {"id": tc.id, "type": "function", "function": {"name": tc.name, "arguments": json.dumps(tc.input)}}
            for tc in response.tool_calls
        ]
    output = _get(response.raw_response, "output") if response.raw_response is not None else None
    if output:
        msg[ITEMS_KEY] = [_dump(i) for i in output]
    return msg


def is_responses_result(raw: Any) -> bool:
    return raw is not None and _get(raw, "object") == "response"
