"""Eval scoring — deterministic assertions + LLM-as-judge.

Deterministic checks are exact/substring/regex matches. The `judge` assertion
sends a rubric + the agent's input/output to a cheap LLM and parses a structured
verdict. All scoring is best-effort: a judge/parse failure marks that assertion
failed with a reason rather than crashing the eval run.
"""

from __future__ import annotations

import json
import logging
import re

from app.core import llm_router

logger = logging.getLogger(__name__)

_REGEX_MAX_PATTERN = 500          # ReDoS guard (same as workflow conditions)
_REGEX_MAX_SOURCE = 10_000
_JUDGE_INPUT_CAP = 2_000
_JUDGE_OUTPUT_CAP = 4_000

_JUDGE_SYSTEM = (
    "You are a strict evaluator. Given a CRITERIA, the agent INPUT and its OUTPUT, "
    "decide whether the output satisfies the criteria. Respond with ONLY a JSON "
    'object: {"pass": true|false, "score": <0..1>, "reasoning": "<one sentence>"}. '
    "No prose, no code fences."
)


def evaluate_deterministic(assertion_type: str, value: str, output: str) -> tuple[bool, str]:
    """Return (passed, detail) for a non-judge assertion."""
    out = output or ""
    low_out = out.lower()
    val = value or ""
    if assertion_type == "contains":
        return (val.lower() in low_out, "")
    if assertion_type == "not_contains":
        return (val.lower() not in low_out, "")
    if assertion_type == "equals":
        return (out.strip().lower() == val.strip().lower(), "")
    if assertion_type == "regex":
        if len(val) > _REGEX_MAX_PATTERN:
            return (False, "pattern too long")
        try:
            return (bool(re.search(val, out[:_REGEX_MAX_SOURCE])), "")
        except re.error as exc:
            return (False, f"invalid regex: {exc}")
    return (False, f"unknown assertion type: {assertion_type}")


def _parse_judge(text: str) -> tuple[bool, float, str]:
    """Extract the JSON verdict from the judge's response."""
    raw = (text or "").strip()
    # Tolerate stray fences/prose by grabbing the first {...} block.
    start, end = raw.find("{"), raw.rfind("}")
    if start != -1 and end > start:
        raw = raw[start:end + 1]
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return (False, 0.0, "judge returned unparseable output")
    passed = bool(data.get("pass", False))
    try:
        score = float(data.get("score", 1.0 if passed else 0.0))
    except (TypeError, ValueError):
        score = 1.0 if passed else 0.0
    score = max(0.0, min(1.0, score))
    reasoning = str(data.get("reasoning", ""))[:1000]
    return (passed, score, reasoning)


async def judge(
    criteria: str, input_text: str, output: str, *, model: str, api_key: str | None = None,
) -> tuple[bool, float, str]:
    """LLM-as-judge verdict for one criteria. Never raises."""
    user = (
        f"CRITERIA:\n{criteria}\n\n"
        f"INPUT:\n{(input_text or '')[:_JUDGE_INPUT_CAP]}\n\n"
        f"OUTPUT:\n{(output or '')[:_JUDGE_OUTPUT_CAP]}"
    )
    try:
        resp = await llm_router.call_llm(
            model=model,
            system_prompt=_JUDGE_SYSTEM,
            messages=[{"role": "user", "content": user}],
            max_tokens=300,
            api_key=api_key,
        )
    except Exception as exc:
        logger.warning("eval_judge_failed model=%s err=%s", model, type(exc).__name__)
        return (False, 0.0, f"judge call failed: {type(exc).__name__}")
    return _parse_judge(resp.text or "")
