"""A stand-in LLM for load tests: waits like a real model call, answers
canned text, costs nothing. Only reachable when FAKE_LLM_ENABLED is set
(refused in production — config.py)."""

from __future__ import annotations

import asyncio
import random

from app.config import get_settings
from app.core.providers.base import LLMResponse, ProviderAdapter
from app.tools.base import Tool

FAKE_MODEL_ID = "loadtest-fake"


class FakeAdapter(ProviderAdapter):
    async def call(self, model: str, system_prompt: str, messages: list[dict], tools: list[Tool] | None = None,
                   max_tokens: int = 4096, api_key: str | None = None, output_schema: dict | None = None) -> LLMResponse:
        ms = get_settings().FAKE_LLM_LATENCY_MS
        await asyncio.sleep(ms * random.uniform(0.8, 1.2) / 1000)
        prompt_chars = len(system_prompt) + sum(len(str(m.get("content") or "")) for m in messages)
        return LLMResponse(text="Load-test answer: done.", stop_reason="end_turn",
                           input_tokens=prompt_chars // 4 + 1, output_tokens=8)

    def format_tool_results(self, tool_calls_with_results: list[dict]) -> list[dict]:
        return [{"role": "user", "content": "\n".join(str(r.get("result")) for r in tool_calls_with_results)}]

    def format_assistant_message(self, response: LLMResponse) -> dict:
        return {"role": "assistant", "content": response.text}
