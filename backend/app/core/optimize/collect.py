"""Assemble the test set of one optimization from what the agent already has:
eval cases (with their assertions) and rated runs (👎 = should be fixed,
👍 = must not get worse). Nothing is run here."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.chat import ChatMessage
from app.models.eval import EvalCaseResult, EvalRun, EvalStatus, EvalSuite
from app.models.run import Run, RunStatus

MAX_FIX = 8
MAX_KEEP = 8
MIN_FIX = 2
_SCAN_RUNS = 60
_REFERENCE_CHARS = 4_000
_HISTORY_TURNS = 6
_HISTORY_CHARS = 2_000
# Assertions a replay can be scored on (faithfulness needs a research run).
_SCORABLE = {"contains", "not_contains", "contains_text", "not_contains_text", "equals", "regex", "judge",
             "retrieves_source", "cites_source"}


async def _eval_cases(db: AsyncSession, agent_id: str, user_id: str) -> tuple[list[dict], list[dict]]:
    fix, keep = [], []
    suites = (
        await db.execute(
            select(EvalSuite).where(EvalSuite.agent_id == agent_id, EvalSuite.user_id == user_id)
            .order_by(EvalSuite.created_at)
        )
    ).scalars().all()
    for suite in suites:
        last = (
            await db.execute(
                select(EvalRun.id).where(EvalRun.suite_id == suite.id, EvalRun.status == EvalStatus.COMPLETED)
                .order_by(EvalRun.created_at.desc()).limit(1)
            )
        ).scalar_one_or_none()
        passed: dict[int, bool] = {}
        if last:
            passed = {
                r.case_index: r.passed for r in (
                    await db.execute(
                        select(EvalCaseResult.case_index, EvalCaseResult.passed)
                        .where(EvalCaseResult.eval_run_id == last)
                    )
                ).all()
            }
        for idx, case in enumerate(suite.cases or []):
            if case.get("research"):
                continue  # ×5–×12 per replay and noisy: not in this version
            assertions = [a for a in case.get("assertions") or [] if a.get("type") in _SCORABLE]
            task = str(case.get("input") or "").strip()
            if not task or not assertions:
                continue
            item = {"source": "eval", "task": task, "assertions": assertions,
                    "suite_id": suite.id, "suite": suite.name, "case_index": idx}
            (fix if passed.get(idx) is False else keep).append(item)
    return fix, keep


async def _chat_history(db: AsyncSession, run_id: str, task: str) -> list[dict] | None:
    """Text of the conversation before a rated chat turn — the replay needs
    the same context ("and in Hanoi?" means nothing on its own)."""
    msg = (await db.execute(select(ChatMessage).where(ChatMessage.run_id == run_id))).scalar_one_or_none()
    if not msg:
        return None
    rows = (
        await db.execute(
            select(ChatMessage.role, ChatMessage.content).where(
                ChatMessage.session_id == msg.session_id, ChatMessage.sequence < msg.sequence,
            ).order_by(ChatMessage.sequence.desc()).limit(_HISTORY_TURNS + 1)
        )
    ).all()
    turns = [{"role": r.role, "content": r.content[:_HISTORY_CHARS]} for r in reversed(rows) if r.content]
    if turns and turns[-1]["role"] == "user" and turns[-1]["content"].strip() == task.strip()[:_HISTORY_CHARS]:
        turns = turns[:-1]  # the rated turn's own question is the task
    return turns[-_HISTORY_TURNS:] or None


async def _rated_runs(db: AsyncSession, agent_id: str, user_id: str) -> tuple[list[dict], list[dict]]:
    in_eval = select(EvalCaseResult.run_id).where(EvalCaseResult.run_id.is_not(None))
    runs = (
        await db.execute(
            select(Run).where(
                Run.agent_id == agent_id, Run.user_id == user_id,
                Run.rating.in_((-1, 1)), Run.status == RunStatus.SUCCESS,
                Run.result.is_not(None), Run.mode != "research", Run.parent_run_id.is_(None),
                Run.id.not_in(in_eval),
            ).order_by(Run.completed_at.desc().nulls_last(), Run.created_at.desc()).limit(_SCAN_RUNS)
        )
    ).scalars().all()
    fix, keep = [], []
    for run in runs:
        # A replay can't re-send the user's uploads; files the run made are fine.
        if any(a.get("source") != "tool" for a in run.attachments or []):
            continue
        fb = run.feedback or {}
        item = {"source": "rating", "task": run.task, "run_id": run.id,
                "reference": (run.result or "")[:_REFERENCE_CHARS],
                "history": await _chat_history(db, run.id, run.task)}
        if run.rating == -1:
            item.update(reason=fb.get("reason"), comment=(fb.get("comment") or "")[:500] or None)
            fix.append(item)
        else:
            keep.append(item)
    return fix, keep


def _dedupe(items: list[dict], seen: set[str], limit: int) -> list[dict]:
    out = []
    for item in items:
        key = " ".join(item["task"].lower().split())[:500]
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
        if len(out) >= limit:
            break
    return out


async def collect(db: AsyncSession, agent: Agent, user_id: str) -> list[dict]:
    """→ cases [{id, kind: fix|keep, source, task, ...}]: eval cases first (exact
    assertions), then the newest rated runs; at most MAX_FIX + MAX_KEEP."""
    eval_fix, eval_keep = await _eval_cases(db, agent.id, user_id)
    run_fix, run_keep = await _rated_runs(db, agent.id, user_id)
    seen: set[str] = set()
    fix = _dedupe(eval_fix + run_fix, seen, MAX_FIX)
    keep = _dedupe(eval_keep + run_keep, seen, MAX_KEEP)
    cases = []
    for kind, items, prefix in (("fix", fix, "f"), ("keep", keep, "k")):
        for i, item in enumerate(items, 1):
            cases.append({"id": f"{prefix}{i}", "kind": kind, **item})
    return cases
