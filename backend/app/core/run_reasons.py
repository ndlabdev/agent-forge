"""Why a run failed, in a few plain reasons (docs/ANALYTICS_PLAN.md Q6) — one
list for Analytics' "Why runs failed", the Runs page's `reason` filter, an
agent's Monitoring tab and the CSV export.

The same rules twice: `reason_sql()` for queries (counting, filtering) and
`reason_of()` in Python; a test keeps them together. First match wins, in the
order below; the words are those of the app's own error messages.
"""

from __future__ import annotations

from sqlalchemy import ColumnElement, String, case, func, literal, or_

from app.models.run import Run, RunStatus

# code, words in the error message (lower case), and whether a time-out
# status alone says it.
REASONS: list[tuple[str, tuple[str, ...]]] = [
    ("time_limit", ("time limit", "timed out", "timeout")),
    ("provider_quota", ("quota",)),
    ("provider_busy", ("overloaded", "rate limit", "too many requests", "429", "temporarily unavailable")),
    ("model_rejected", ("rejected the request", "invalid_request", "unsupported")),
    ("out_of_credits", ("insufficient credits", "not enough credits", "out of credits", "budget limit exceeded")),
    ("step_limit", ("max steps", "max_tool_calls", "step limit")),
    ("tools_unavailable", ("unknown tool", "tool execution failed", "tools couldn", "tool is unavailable")),
]
CODES = [code for code, _ in REASONS] + ["other"]
FAILED = (RunStatus.ERROR, RunStatus.TIMEOUT)


def reason_of(status: str | None, message: str | None) -> str | None:
    """The reason a failed run failed; None for one that didn't fail."""
    if status not in FAILED:
        return None
    if status == RunStatus.TIMEOUT:
        return "time_limit"
    text = (message or "").lower()
    for code, words in REASONS:
        if any(w in text for w in words):
            return code
    return "other"


def reason_sql() -> ColumnElement[str]:
    """SQL for `reason_of(Run.status, Run.error_message)`."""
    msg = func.lower(func.coalesce(Run.error_message, ""))
    whens = [(Run.status.not_in(FAILED), literal(None, String)), (Run.status == RunStatus.TIMEOUT, "time_limit")]
    for code, words in REASONS:
        whens.append((or_(*[msg.contains(w, autoescape=True) for w in words]), code))
    return case(*whens, else_="other")
