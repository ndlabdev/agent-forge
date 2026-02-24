import asyncio
import time
from typing import Any

import anthropic
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import llm_router
from app.models.agent import Agent
from app.models.run import Run

MAX_STEPS = 15
TIMEOUT_SECONDS = 120


class AgentEngine:
    async def run(
        self,
        agent: Agent,
        run: Run,
        user_tier: str,
        db: AsyncSession,
    ) -> tuple[str, list[dict[str, Any]], int, float, str]:
        """
        Execute agent core loop.
        Returns: (result, steps, total_tokens, total_cost, model_used)
        Raises: TimeoutError, RuntimeError
        """
        model = llm_router.select_model(user_tier, agent.model_preference, run.task)
        messages: list[dict] = [{"role": "user", "content": run.task}]
        steps: list[dict[str, Any]] = []
        total_tokens = 0
        total_cost = 0.0

        async def _loop() -> tuple[str, list[dict[str, Any]], int, float]:
            nonlocal total_tokens, total_cost

            for step_num in range(1, MAX_STEPS + 1):
                response: anthropic.types.Message = await llm_router.call_llm(
                    model=model,
                    system_prompt=agent.system_prompt,
                    messages=messages,
                )

                # Track usage
                usage = response.usage
                step_tokens = usage.input_tokens + usage.output_tokens
                total_tokens += step_tokens
                total_cost += _estimate_cost(model, usage.input_tokens, usage.output_tokens)

                # Extract text content from response
                text_content = _extract_text(response)

                step_record: dict[str, Any] = {
                    "step": step_num,
                    "model": model,
                    "stop_reason": response.stop_reason,
                    "tokens": step_tokens,
                    "output": text_content,
                }

                # If model wants to use tools → Phase 2
                if response.stop_reason == "tool_use":
                    tool_uses = [b for b in response.content if b.type == "tool_use"]
                    step_record["tool_calls"] = [{"name": t.name, "input": t.input} for t in tool_uses]
                    steps.append(step_record)
                    # TODO: execute tools in Phase 2
                    # For now, treat as done
                    return text_content, steps, total_tokens, total_cost

                # Normal end — done
                steps.append(step_record)
                if response.stop_reason == "end_turn":
                    return text_content, steps, total_tokens, total_cost

                # Model hit max_tokens mid-response → ask it to continue
                if response.stop_reason == "max_tokens":
                    steps.append(step_record)
                    messages.append({"role": "assistant", "content": text_content})
                    messages.append({"role": "user", "content": "Continue."})
                    continue

                # Unexpected stop reason
                steps.append(step_record)
                return text_content, steps, total_tokens, total_cost

            raise RuntimeError("MAX_STEPS reached without completing task")

        result_text, result_steps, tokens, cost = await asyncio.wait_for(
            _loop(), timeout=TIMEOUT_SECONDS
        )
        return result_text, result_steps, tokens, cost, model


def _extract_text(response: anthropic.types.Message) -> str:
    parts = [b.text for b in response.content if hasattr(b, "text")]
    return "\n".join(parts)


def _estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """Rough cost estimate in USD based on public pricing."""
    pricing: dict[str, tuple[float, float]] = {
        # (input per 1M tokens, output per 1M tokens)
        llm_router.HAIKU: (0.80, 4.00),
        llm_router.SONNET: (3.00, 15.00),
    }
    in_price, out_price = pricing.get(model, (3.00, 15.00))
    return (input_tokens * in_price + output_tokens * out_price) / 1_000_000
