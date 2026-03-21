"""Convert successful agent runs into OpenAI fine-tuning JSONL format.

Each run becomes one training example with:
  - system message (agent system prompt)
  - user message (task)
  - assistant message(s) with tool calls reconstructed from run steps
"""

import json
import logging
from typing import Any

logger = logging.getLogger(__name__)


def _build_tool_calls_from_step(step: dict) -> list[dict]:
    """Extract OpenAI-format tool_calls from a run step record."""
    tool_calls = []
    for tc in step.get("tool_calls", []):
        if not tc.get("name"):
            continue
        tool_calls.append({
            "id": tc.get("id", f"call_{len(tool_calls)}"),
            "type": "function",
            "function": {
                "name": tc["name"],
                "arguments": json.dumps(tc.get("input", {})),
            },
        })
    return tool_calls


def _build_tool_result_messages(step: dict) -> list[dict]:
    """Build tool result messages from a step's tool_calls."""
    messages = []
    for tc in step.get("tool_calls", []):
        result = tc.get("result", "")
        if tc.get("is_error"):
            result = f"Error: {result}"
        messages.append({
            "role": "tool",
            "tool_call_id": tc.get("id", ""),
            "content": result[:4000],  # truncate large tool results
        })
    return messages


def run_to_training_example(
    system_prompt: str,
    task: str,
    result: str,
    steps: list[dict[str, Any]],
    tools: list[str] | None = None,
) -> dict | None:
    """Convert a single run into an OpenAI fine-tuning training example.

    Returns a dict with {"messages": [...]} or None if the run can't be converted.
    """
    if not result or not task:
        return None

    messages: list[dict] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": task},
    ]

    if not steps:
        # Simple single-turn: just task → result
        messages.append({"role": "assistant", "content": result})
        return {"messages": messages}

    # Multi-step: reconstruct the conversation with tool calls
    for step in steps:
        tool_calls = _build_tool_calls_from_step(step)
        output_text = step.get("output", "")

        if tool_calls:
            # Assistant message with tool calls
            assistant_msg: dict = {"role": "assistant"}
            if output_text:
                assistant_msg["content"] = output_text
            else:
                assistant_msg["content"] = None
            assistant_msg["tool_calls"] = tool_calls
            messages.append(assistant_msg)

            # Tool result messages
            messages.extend(_build_tool_result_messages(step))
        elif output_text:
            # Text-only step (continuation or final)
            messages.append({"role": "assistant", "content": output_text})

    # Ensure the last message is from assistant with the final result
    if messages[-1].get("role") != "assistant" or messages[-1].get("tool_calls"):
        messages.append({"role": "assistant", "content": result})

    return {"messages": messages}


def runs_to_jsonl(
    runs_data: list[dict[str, Any]],
) -> str:
    """Convert multiple runs into JSONL string for OpenAI fine-tuning.

    Each item in runs_data should have:
      - system_prompt: str
      - task: str
      - result: str
      - steps: list[dict]
      - tools: list[str] | None (optional)

    Returns JSONL string (newline-delimited JSON).
    """
    lines: list[str] = []

    for run_data in runs_data:
        example = run_to_training_example(
            system_prompt=run_data["system_prompt"],
            task=run_data["task"],
            result=run_data["result"],
            steps=run_data.get("steps", []),
            tools=run_data.get("tools"),
        )
        if example:
            lines.append(json.dumps(example, ensure_ascii=False))

    return "\n".join(lines)
