import collections
import hashlib
import logging
import threading
from collections.abc import AsyncIterator

from google import genai
from google.genai import types

from app.config import get_settings
from app.core.circuit_breaker import circuit_breaker
from app.core.providers.base import LLMResponse, ProviderAdapter, StreamEvent, ToolCall
from app.tools.base import Tool

logger = logging.getLogger(__name__)

settings = get_settings()

_client: genai.Client | None = None
_client_lock = threading.Lock()


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                if not settings.GOOGLE_API_KEY:
                    raise ValueError("GOOGLE_API_KEY is not configured")
                _client = genai.Client(api_key=settings.GOOGLE_API_KEY)
    return _client


_byok_clients: collections.OrderedDict[str, genai.Client] = collections.OrderedDict()
_byok_lock = threading.Lock()
_BYOK_MAX_CLIENTS = 128


def _get_byok_client(key_hash: str, api_key: str) -> genai.Client:
    with _byok_lock:
        if key_hash in _byok_clients:
            _byok_clients.move_to_end(key_hash)
            return _byok_clients[key_hash]
        if len(_byok_clients) >= _BYOK_MAX_CLIENTS:
            _byok_clients.popitem(last=False)
        client = genai.Client(api_key=api_key)
        _byok_clients[key_hash] = client
        return client


# Map Gemini finish reasons to unified stop reasons
_STOP_REASON_MAP = {
    "STOP": "end_turn",
    "MAX_TOKENS": "max_tokens",
    "SAFETY": "end_turn",
    "RECITATION": "end_turn",
}


def _append_streamed_part(parts: list[types.Part], part: types.Part) -> None:
    """Collect a streamed part, merging consecutive plain-text fragments.

    Text arrives split across many chunks; merging plain fragments keeps the
    replayed history compact. Any part carrying something besides plain text
    (a function call, a thought flag, a thought_signature) is kept verbatim.
    """
    payload = part.model_dump(exclude_none=True)
    if not payload or payload == {"text": ""}:
        return  # empty keep-alive fragment — nothing to replay
    is_plain_text = bool(part.text) and not part.thought and not part.thought_signature and not part.function_call
    if is_plain_text and parts:
        prev = parts[-1]
        prev_plain = bool(prev.text) and not prev.thought and not prev.thought_signature and not prev.function_call
        if prev_plain:
            parts[-1] = types.Part(text=prev.text + part.text)
            return
    parts.append(part)


class GoogleAdapter(ProviderAdapter):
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
        if api_key:
            key_hash = hashlib.sha256(api_key.encode()).hexdigest()[:16]
            client = _get_byok_client(key_hash, api_key)
            cb_key = f"google:{key_hash}"
        else:
            client = _get_client()
            cb_key = "google"

        # Build Gemini-format contents
        contents = self._build_contents(messages)

        # Build config
        config_kwargs: dict = {
            "max_output_tokens": max_tokens,
            "system_instruction": system_prompt,
        }

        if tools:
            gemini_tools = types.Tool(
                function_declarations=[self._format_tool_schema(t) for t in tools],
            )
            config_kwargs["tools"] = [gemini_tools]
        if output_schema and output_schema.get("google"):
            config_kwargs["response_mime_type"] = "application/json"
            config_kwargs["response_json_schema"] = output_schema["google"]

        config = types.GenerateContentConfig(**config_kwargs)

        import time as _time
        from app.core.metrics import llm_request_duration_seconds, llm_requests_total
        _llm_start = _time.monotonic()
        try:
            async with circuit_breaker(cb_key):
                response = await client.aio.models.generate_content(
                    model=model,
                    contents=contents,
                    config=config,
                )
            llm_requests_total.labels("google", model, "success").inc()
        except Exception:
            llm_requests_total.labels("google", model, "error").inc()
            raise
        finally:
            llm_request_duration_seconds.labels("google", model).observe(_time.monotonic() - _llm_start)

        if not response.candidates:
            raise RuntimeError("Gemini returned no candidates")
        candidate = response.candidates[0]
        if not candidate.content or not candidate.content.parts:
            raise RuntimeError("Gemini returned empty content")

        # Extract text and tool calls from parts
        text_parts = []
        tool_calls = []
        for part in candidate.content.parts:
            if part.text:
                text_parts.append(part.text)
            elif part.function_call:
                fc = part.function_call
                tool_calls.append(ToolCall(
                    id=fc.name,  # Gemini uses function name as ID
                    name=fc.name,
                    input=dict(fc.args) if fc.args else {},
                ))

        text = "\n".join(text_parts)

        # Determine stop reason
        if tool_calls:
            stop_reason = "tool_use"
        else:
            raw_reason = str(candidate.finish_reason) if candidate.finish_reason else "STOP"
            # finish_reason might be an enum like FinishReason.STOP
            reason_str = raw_reason.split(".")[-1] if "." in raw_reason else raw_reason
            stop_reason = _STOP_REASON_MAP.get(reason_str, "end_turn")

        # Extract usage. `prompt_token_count` already includes implicit-cache
        # hits; `cached_content_token_count` is that cached subset.
        input_tokens = 0
        output_tokens = 0
        cache_read_tokens = 0
        if response.usage_metadata:
            input_tokens = response.usage_metadata.prompt_token_count or 0
            output_tokens = response.usage_metadata.candidates_token_count or 0
            cache_read_tokens = response.usage_metadata.cached_content_token_count or 0

        return LLMResponse(
            text=text,
            tool_calls=tool_calls,
            stop_reason=stop_reason,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_read_tokens=cache_read_tokens,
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
        if api_key:
            key_hash = hashlib.sha256(api_key.encode()).hexdigest()[:16]
            client = _get_byok_client(key_hash, api_key)
            cb_key = f"google:{key_hash}"
        else:
            client = _get_client()
            cb_key = "google"

        contents = self._build_contents(messages)

        config_kwargs: dict = {
            "max_output_tokens": max_tokens,
            "system_instruction": system_prompt,
        }
        if tools:
            gemini_tools = types.Tool(
                function_declarations=[self._format_tool_schema(t) for t in tools],
            )
            config_kwargs["tools"] = [gemini_tools]
        if output_schema and output_schema.get("google"):
            config_kwargs["response_mime_type"] = "application/json"
            config_kwargs["response_json_schema"] = output_schema["google"]

        config = types.GenerateContentConfig(**config_kwargs)

        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []
        # The model's parts exactly as streamed. Gemini 3 models attach a
        # thought_signature to function-call (and some text) parts and reject
        # the next turn if it is missing, so the assistant message must be
        # built from these originals — never re-created from name/args.
        model_parts: list[types.Part] = []
        input_tokens = 0
        output_tokens = 0
        cache_read_tokens = 0

        await circuit_breaker._before(cb_key)
        try:
            stream = await client.aio.models.generate_content_stream(
                model=model,
                contents=contents,
                config=config,
            )
        except Exception:
            await circuit_breaker.record_failure(cb_key)
            raise
        try:
            async for chunk in stream:
                if chunk.usage_metadata:
                    input_tokens = chunk.usage_metadata.prompt_token_count or 0
                    output_tokens = chunk.usage_metadata.candidates_token_count or 0
                    cache_read_tokens = chunk.usage_metadata.cached_content_token_count or 0

                if not chunk.candidates:
                    continue

                candidate = chunk.candidates[0]
                if not candidate.content or not candidate.content.parts:
                    continue

                for part in candidate.content.parts:
                    _append_streamed_part(model_parts, part)
                    if part.text:
                        text_parts.append(part.text)
                        yield StreamEvent(type="text_delta", text=part.text)
                    elif part.function_call:
                        fc = part.function_call
                        tool_calls.append(ToolCall(
                            id=fc.name,
                            name=fc.name,
                            input=dict(fc.args) if fc.args else {},
                        ))
        except Exception:
            await circuit_breaker.record_failure(cb_key)
            raise

        await circuit_breaker.record_success(cb_key)

        text = "".join(text_parts)
        stop_reason = "tool_use" if tool_calls else "end_turn"

        llm_response = LLMResponse(
            text=text,
            tool_calls=tool_calls,
            stop_reason=stop_reason,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_read_tokens=cache_read_tokens,
            # Same shape as the non-streaming response so format_assistant_message
            # replays the original parts (with their thought signatures).
            raw_response=types.GenerateContentResponse(
                candidates=[types.Candidate(content=types.Content(role="model", parts=model_parts))],
            ) if model_parts else None,
        )
        if response_holder is not None:
            response_holder.append(llm_response)

    def format_tool_results(self, tool_calls_with_results: list[dict]) -> list[dict]:
        # Gemini expects function response parts in a single user message
        parts = []
        for tc in tool_calls_with_results:
            parts.append(types.Part.from_function_response(
                name=tc["id"],  # Gemini uses function name as ID
                response={"result": tc["result"], "is_error": tc["is_error"]},
            ))
        return [{"role": "user", "parts": parts}]

    def format_assistant_message(self, response: LLMResponse) -> dict:
        # Streaming path: raw_response is None, build from LLMResponse fields
        if response.raw_response is None:
            parts = []
            if response.text:
                parts.append(types.Part(text=response.text))
            for tc in response.tool_calls:
                parts.append(types.Part.from_function_call(
                    name=tc.name,
                    args=tc.input,
                ))
            return {"role": "model", "parts": parts}

        # Non-streaming path: use raw SDK response
        candidate = response.raw_response.candidates[0]
        if not candidate.content or not candidate.content.parts:
            return {"role": "model", "parts": []}
        return {"role": "model", "parts": candidate.content.parts}

    def _build_contents(self, messages: list[dict]) -> list:
        """Convert generic messages to Gemini Content format."""
        import base64 as _b64

        contents = []
        for msg in messages:
            role = msg["role"]
            # Map roles: user → user, assistant → model
            if role == "assistant":
                role = "model"

            content = msg.get("content")
            parts = msg.get("parts")

            if parts:
                # Already in Gemini format (from format_assistant_message or format_tool_results)
                contents.append(types.Content(role=role, parts=parts))
            elif isinstance(content, str):
                contents.append(types.Content(role=role, parts=[types.Part(text=content)]))
            elif isinstance(content, list):
                converted_parts = []
                for block in content:
                    if not isinstance(block, dict):
                        # Pre-built Part (tool results from format_tool_results)
                        converted_parts.append(block)
                        continue
                    btype = block.get("type")
                    if btype == "text":
                        converted_parts.append(types.Part(text=block.get("text", "")))
                    elif btype == "image":
                        src = block.get("source") or {}
                        if src.get("type") == "base64":
                            raw = _b64.b64decode(src.get("data", ""))
                            converted_parts.append(types.Part.from_bytes(
                                data=raw, mime_type=src.get("media_type", "image/png"),
                            ))
                    else:
                        # Unknown / pre-built Part — pass through
                        converted_parts.append(block)
                contents.append(types.Content(role=role, parts=converted_parts))
            else:
                contents.append(types.Content(role=role, parts=[types.Part(text=str(content))]))

        return contents

    def _format_tool_schema(self, tool: Tool) -> dict:
        """Convert tool definition to Gemini FunctionDeclaration format."""
        return {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.input_schema,
        }
