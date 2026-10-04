"""Research plans: generate one (the brief), or validate one the user edited.

A plan is what the pipeline researches — title, report language, objective,
sub-questions with their search queries — plus clarifying questions the
planner had, each with the assumption it made. The user can review and edit
it before the run (POST /agents/{id}/research/plan); the run then uses that
plan as is, so planning is never paid for twice.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from app.core.research import prompts
from app.core.research.llm import ResearchLLM
from app.core.research.profiles import DepthProfile

logger = logging.getLogger(__name__)

MAX_TITLE = 200
MAX_OBJECTIVE = 1_000
MAX_QUESTION = 500
MAX_QUERY = 200
MAX_CLARIFICATIONS = 3
MAX_ANSWER = 500
_CONTEXT_TURNS = 6
_CONTEXT_TURN_CHARS = 800


class PlanError(ValueError):
    """A user-edited plan that can't be run (empty, or beyond the depth's limits)."""


def _clean(value: Any, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def conversation_context(history: list[dict] | None) -> str:
    """The last turns of a chat, for resolving "research this further"."""
    lines = []
    for turn in (history or [])[-_CONTEXT_TURNS:]:
        content = turn.get("content")
        if isinstance(content, list):  # multimodal turns: keep the text parts
            content = " ".join(b.get("text", "") for b in content if isinstance(b, dict))
        text = _clean(content, _CONTEXT_TURN_CHARS)
        if text:
            lines.append(f"{turn.get('role', 'user')}: {text}")
    return "\n".join(lines)


def clean_answers(answers: list[dict] | None) -> list[dict]:
    out = []
    for a in (answers or [])[:MAX_CLARIFICATIONS]:
        q, ans = _clean(a.get("question"), MAX_QUESTION), _clean(a.get("answer"), MAX_ANSWER)
        if q and ans:
            out.append({"question": q, "answer": ans})
    return out


def objective_with_answers(objective: str, answers: list[dict]) -> str:
    """The user's answers travel with the objective, so extraction and writing
    respect them even when the plan wasn't regenerated after answering."""
    if not answers:
        return objective
    extra = "; ".join(f"{a['question']} → {a['answer']}" for a in answers)
    return f"{objective} (User clarifications: {extra})"


def _subquestions(raw: Any, depth: DepthProfile, *, strict: bool) -> list[dict]:
    subs = []
    items = raw if isinstance(raw, list) else []
    if strict and len(items) > depth.max_subquestions:
        raise PlanError(f"{depth.name} research allows at most {depth.max_subquestions} sub-questions")
    for item in items[: depth.max_subquestions]:
        if not isinstance(item, dict):
            continue
        question = _clean(item.get("question"), MAX_QUESTION)
        if not question:
            continue
        queries = list(dict.fromkeys(q for q in (_clean(x, MAX_QUERY) for x in item.get("queries") or []) if q))
        if strict and len(queries) > depth.queries_per_subquestion:
            raise PlanError(
                f"{depth.name} research allows at most {depth.queries_per_subquestion} queries per sub-question"
            )
        subs.append({"question": question, "queries": queries[: depth.queries_per_subquestion] or [question]})
    return subs


def _plan(data: dict, question: str, depth: DepthProfile, *, strict: bool) -> dict:
    subs = _subquestions(data.get("subquestions"), depth, strict=strict)
    if not subs:
        if strict:
            raise PlanError("The plan needs at least one sub-question")
        subs = [{"question": _clean(question, MAX_QUESTION), "queries": [_clean(question, MAX_QUERY)]}]
    clarifications = []
    for c in (data.get("clarifications") or [])[:MAX_CLARIFICATIONS]:
        if isinstance(c, dict) and _clean(c.get("question"), MAX_QUESTION):
            clarifications.append({
                "question": _clean(c.get("question"), MAX_QUESTION),
                "assumption": _clean(c.get("assumption"), MAX_ANSWER),
            })
    return {
        "title": _clean(data.get("title"), MAX_TITLE) or _clean(question, MAX_TITLE),
        "language": _clean(data.get("language"), 10).lower() or "en",
        "objective": _clean(data.get("objective"), MAX_OBJECTIVE) or _clean(question, MAX_OBJECTIVE),
        "subquestions": subs,
        "clarifications": clarifications,
    }


def validate_plan(plan: dict, depth: DepthProfile) -> dict:
    """A user-edited plan, cleaned; raises PlanError when it exceeds the
    depth (the depth's price assumes its limits) or has no sub-question."""
    if not isinstance(plan, dict):
        raise PlanError("Invalid plan")
    return _plan(plan, plan.get("title") or "", depth, strict=True)


async def make_plan(
    llm: ResearchLLM, question: str, depth: DepthProfile, *,
    context: str = "", answers: list[dict] | None = None,
) -> dict:
    """One smart-model call. Never fails: an unusable reply becomes a
    one-sub-question plan for the question as asked."""
    parts = []
    if context:
        parts.append(f"CONVERSATION:\n{context}")
    parts.append(f"REQUEST:\n{question}")
    if answers:
        parts.append("ANSWERS:\n" + "\n".join(f"- {a['question']} → {a['answer']}" for a in answers))
    data = await llm.json("smart", prompts.BRIEF.format(
        today=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        max_subquestions=depth.max_subquestions, queries=depth.queries_per_subquestion,
    ), "\n\n".join(parts), max_tokens=2048)
    if not isinstance(data, dict):
        logger.warning("research_brief_unparseable")
        data = {}
    plan = _plan(data, question, depth, strict=False)
    if answers:
        plan["clarifications"] = []  # answered: don't ask again
    return plan
