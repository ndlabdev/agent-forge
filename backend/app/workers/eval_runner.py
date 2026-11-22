"""Run an eval: an agent over the cases of a suite, each case scored.

Built like a batch (workers/batch_runner.py). The case results of an eval
(`eval_case_results`, one row per case, made when it starts with the case as
it was) are the queue of record, and nothing watches an eval while it runs:

- `advance` hands out as many pending cases as may run now — each becomes an
  ordinary run (origin "eval": its tools run as dry runs), enqueued like any
  other — and ends the eval when nothing is left. Milliseconds, safe to call
  at any time from anywhere.
- `on_run_ended` is called when a run finishes; a case's run asks for the case
  to be scored (`score`, its own task: an LLM judge can take seconds).
- `score` claims the case (running → scoring), scores it outside any
  transaction, records it, and asks for the next `advance`.
- `sweep` (every 2 minutes) repairs what a dead worker or a lost task left
  behind.

A case's run has an id derived from (eval, case), so handing a case out twice
can't make two runs or charge twice. At most `concurrency` cases of an eval
run at a time, and they count towards the owner's plan limit of concurrent
runs like any other run.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.eval import EvalCaseResult, EvalRun, EvalStatus, EvalSuite
from app.models.organization import Organization
from app.models.run import Run, RunStatus
from app.models.user import User
from app.workers import tasks

logger = logging.getLogger(__name__)

DEFAULT_CONCURRENCY = 3
MAX_CONCURRENCY = {"pro": 5, "business": 10}

PENDING, RUNNING, SCORING, CANCELLED = "pending", "running", "scoring", "cancelled"
SCORED = frozenset({"success", "error", "timeout"})
# A case claimed for scoring this long after its run ended was left by a dead worker.
SCORING_STALE = timedelta(minutes=10)

# A run that failed for a reason every later case would fail for too.
_STOPPING_ERRORS = (
    ("INSUFFICIENT_CREDITS", "The eval stopped: out of credits"),
    ("Insufficient credits", "The eval stopped: out of credits"),
    ("AGENT_DELETED", "The eval stopped: the agent is no longer available"),
)

_NAMESPACE = uuid.UUID("5b0f6c1e-7d43-4f0b-9a55-2e8c1d7a4b10")  # as before: a case's run id is stable


def run_id_of(eval_run_id: str, case_index: int, attempt: int = 0) -> str:
    """The run of one attempt at one case — the same however often it is handed out."""
    suffix = f":{attempt}" if attempt else ""
    return str(uuid.uuid5(_NAMESPACE, f"{eval_run_id}:{case_index}{suffix}"))


def max_concurrency(tier: str) -> int:
    return MAX_CONCURRENCY.get(tier, DEFAULT_CONCURRENCY)


def _session() -> Any:
    return tasks.infra._get_session_factory()()


def _enqueue(task: Any, arg: str) -> None:
    task.delay(arg)


async def nudge(eval_run_id: str) -> None:
    """Ask for an advance (best effort: the sweep advances within 2 minutes)."""
    try:
        await asyncio.to_thread(_enqueue, tasks.run_eval_task, eval_run_id)
    except Exception:
        logger.warning("eval_advance_enqueue_failed eval=%s", eval_run_id, exc_info=True)


# ── Starting ─────────────────────────────────────────────────


def add_cases(db: AsyncSession, eval_run: EvalRun, cases: list[dict], repeats: int = 1) -> None:
    """One pending result per case and attempt, with the case as it is now (the caller commits)."""
    db.add_all([
        EvalCaseResult(eval_run_id=eval_run.id, case_index=i, attempt=attempt, input=str(case.get("input", "")),
                       status=PENDING, case_def=case, passed=False)
        for attempt in range(repeats) for i, case in enumerate(cases)
    ])


# ── Unsaved settings ─────────────────────────────────────────


async def draft_of(db: AsyncSession, run_id: str) -> dict | None:
    """The unsaved settings the eval this run is a case of tests (None: the agent as saved)."""
    return (await db.execute(
        select(EvalRun.draft).join(EvalCaseResult, EvalCaseResult.eval_run_id == EvalRun.id)
        .where(EvalCaseResult.run_id == run_id).limit(1))).scalar_one_or_none()


def apply_draft(db: AsyncSession, agent: Agent, draft: dict) -> None:
    """Give *agent* the unsaved settings — on the object only: it leaves the
    session first, so nothing this run commits can write them to the agent."""
    from decimal import Decimal

    from app.schemas.eval import DRAFT_FIELDS
    db.expunge(agent)
    for field in DRAFT_FIELDS:
        if field in draft:
            value = draft[field]
            setattr(agent, field, Decimal(str(value)) if field == "max_budget" else value)
    # Draft instructions are what's being tested: they replace a linked
    # Prompt Library prompt for this run (which would otherwise be used).
    if draft.get("system_prompt"):
        agent.prompt_template_id = None


# ── Comparing with the baseline ──────────────────────────────


def case_key(row: EvalCaseResult) -> str:
    """Which case a result is of: its id, or (results from before case ids) its position."""
    return (row.case_def or {}).get("id") or f"#{row.case_index}"


def _verdicts(rows: list[EvalCaseResult]) -> dict[str, str]:
    """Each case over all its runs: pass (every run passed), fail (none), flaky."""
    runs: dict[str, list[bool]] = {}
    for r in rows:
        if r.status in SCORED:
            runs.setdefault(case_key(r), []).append(bool(r.passed))
    return {k: "pass" if all(v) else "fail" if not any(v) else "flaky" for k, v in runs.items()}


async def compare(db: AsyncSession, eval_run: EvalRun, results: list[EvalCaseResult]
                  ) -> tuple[dict[int, str], dict | None, dict[int, str]]:
    """(regressions by case_index, the baseline's id / version / revision / date,
    the baseline's answer by case_index) — cases matched by id, never by position."""
    regressions: dict[int, str] = {}
    outputs: dict[int, str] = {}
    if not eval_run.baseline_run_id:
        return regressions, None, outputs
    base = await db.get(EvalRun, eval_run.baseline_run_id)
    if base is None:
        return regressions, None, outputs
    meta = {"id": base.id, "agent_version": base.agent_version, "suite_revision": base.suite_revision,
            "created_at": base.created_at}
    base_rows = (await db.execute(select(EvalCaseResult).where(EvalCaseResult.eval_run_id == base.id))).scalars().all()
    was, now = _verdicts(list(base_rows)), _verdicts(results)
    first_output: dict[str, str] = {}
    for b in sorted(base_rows, key=lambda r: r.attempt or 0):
        if b.status in SCORED:
            first_output.setdefault(case_key(b), (b.output or "")[:4000])
    for r in results:
        key = case_key(r)
        if key not in was or key not in now or r.case_index in regressions:
            continue
        if key in first_output:
            outputs[r.case_index] = first_output[key]
        before, after = was[key], now[key]
        regressions[r.case_index] = (
            "flaky" if after == "flaky"
            else "regressed" if before == "pass" and after == "fail"
            else "fixed" if before != "pass" and after == "pass"
            else "same")
    return regressions, meta, outputs


# ── Handing out cases ────────────────────────────────────────


async def _count(db: AsyncSession, eval_run_id: str, *statuses: str) -> int:
    return (await db.execute(select(func.count()).select_from(EvalCaseResult).where(
        EvalCaseResult.eval_run_id == eval_run_id, EvalCaseResult.status.in_(statuses)))).scalar_one()


async def advance(eval_run_id: str) -> int:
    """Hand out the cases that may run now; end the eval when none are left.
    Returns how many runs were enqueued."""
    to_enqueue: list[tuple[str, str]] = []  # (case result id, run id)
    ended = None

    async with _session() as db:
        # One advance per eval at a time.
        eval_run = (await db.execute(
            select(EvalRun).where(EvalRun.id == eval_run_id).with_for_update())).scalar_one_or_none()
        if eval_run is None or (eval_run.status in EvalStatus.TERMINAL and eval_run.status != EvalStatus.CANCELLED):
            return 0
        if eval_run.status == EvalStatus.CANCELLED or eval_run.error_message:
            # Cancelled, or stopped (out of credits…): nothing more is handed
            # out; it is closed once the cases under way are scored.
            await db.execute(update(EvalCaseResult).where(
                EvalCaseResult.eval_run_id == eval_run_id, EvalCaseResult.status == PENDING).values(status=CANCELLED))
        under_way = await _count(db, eval_run_id, RUNNING, SCORING)
        pending = await _count(db, eval_run_id, PENDING)

        if pending == 0:
            if under_way == 0 and eval_run.completed_at is None:
                ended = await _end(db, eval_run)
            await db.commit()
        else:
            owner = (await db.execute(
                select(Agent, User).join(User, User.id == EvalRun.user_id)
                .select_from(EvalRun).join(Agent, Agent.id == EvalRun.agent_id)
                .where(EvalRun.id == eval_run_id))).one_or_none()
            if owner is None or not owner[0].is_active or not owner[1].is_active:
                eval_run.error_message = "The eval stopped: the agent or its owner is no longer available"
                await db.commit()
                await nudge(eval_run_id)
                return 0
            agent, user = owner
            tier = user.tier
            if agent.org_id:
                tier = (await db.execute(select(Organization.tier).where(
                    Organization.id == agent.org_id, Organization.is_active.is_(True)))).scalar_one_or_none() or tier
            if eval_run.started_at is None:
                eval_run.started_at = datetime.now(timezone.utc)

            # The same lock the API takes when it starts a run: a run started by
            # hand and a case handed out here can't both take the last slot.
            await db.execute(select(func.pg_advisory_xact_lock(func.hashtext(eval_run.user_id))))
            active = (await db.execute(select(func.count()).select_from(Run).where(
                Run.user_id == eval_run.user_id, Run.status.in_(RunStatus.COUNTED)))).scalar_one()
            from app.core.llm_router import get_concurrent_limit
            slots = min(min(eval_run.concurrency or DEFAULT_CONCURRENCY, max_concurrency(tier)) - under_way,
                        get_concurrent_limit(tier) - active)
            if slots > 0:
                cases = (await db.execute(
                    select(EvalCaseResult)
                    .where(EvalCaseResult.eval_run_id == eval_run_id, EvalCaseResult.status == PENDING)
                    .order_by(EvalCaseResult.attempt, EvalCaseResult.case_index).limit(slots)
                    .with_for_update(skip_locked=True))).scalars().all()
                for case in cases:
                    run_id = run_id_of(eval_run_id, case.case_index, case.attempt or 0)
                    run_status = (await db.execute(select(Run.status).where(Run.id == run_id))).scalar_one_or_none()
                    if run_status is None:
                        research = (case.case_def or {}).get("research")
                        db.add(Run(
                            id=run_id, agent_id=agent.id, user_id=eval_run.user_id, task=case.input,
                            status=RunStatus.PENDING, origin=tasks.EVAL_ORIGIN,
                            mode="pipeline" if agent.pipeline else "research" if research else "standard",
                            research={"depth": research.get("depth", "quick"), "include_kb": True} if research else None,
                        ))
                        await db.flush()  # the run first: the case refers to it
                        run_status = RunStatus.PENDING
                    case.run_id, case.status = run_id, RUNNING
                    if run_status == RunStatus.PENDING:
                        to_enqueue.append((case.id, run_id))
            await db.commit()

    if ended:
        await _tell_ended(*ended)

    not_queued: list[str] = []
    for case_id, run_id in to_enqueue:
        try:
            await asyncio.to_thread(_enqueue, tasks.run_agent_task, run_id)
        except Exception:
            logger.warning("eval_enqueue_failed eval=%s run=%s", eval_run_id, run_id, exc_info=True)
            not_queued.append(case_id)
    if not_queued:
        # The broker didn't take them: pending again (their runs stay, and are
        # enqueued by the next advance).
        async with _session() as db:
            await db.execute(update(EvalCaseResult).where(
                EvalCaseResult.id.in_(not_queued), EvalCaseResult.status == RUNNING).values(status=PENDING))
            await db.commit()
    return len(to_enqueue) - len(not_queued)


async def _bill_judge(db: AsyncSession, eval_run: EvalRun) -> int:
    """The judge calls the platform paid for: one credit per JUDGE_CALLS_PER_CREDIT,
    rounded up, taken once when the eval ends (never below zero: the cases were
    already paid for, the judge comes last)."""
    from app.models.credit_transaction import CreditTransaction
    from app.schemas.eval import JUDGE_CALLS_PER_CREDIT
    calls = eval_run.judge_calls or 0
    credits = -(-calls // JUDGE_CALLS_PER_CREDIT)
    if credits <= 0:
        return 0
    agent_org = (await db.execute(select(Agent.org_id).where(Agent.id == eval_run.agent_id))).scalar_one_or_none()
    pool = Organization if agent_org else User
    pool_id = agent_org or eval_run.user_id
    balance = (await db.execute(
        update(pool).where(pool.id == pool_id).values(credits=func.greatest(pool.credits - credits, 0))
        .returning(pool.credits))).scalar_one_or_none()
    db.add(CreditTransaction(
        user_id=eval_run.user_id, org_id=agent_org, type="deduction", amount=-credits,
        balance_after=balance if balance is not None else 0,
        description=f"Eval judge: {calls} model-judged checks", reference_id=eval_run.id,
    ))
    return credits


KEEP_EVALS_PER_SUITE = 50


async def _end(db: AsyncSession, eval_run: EvalRun) -> tuple[str, str, str]:
    judged = await _bill_judge(db, eval_run)
    await tasks.evals._finalize_eval_run(db, eval_run, eval_run.total_cases, interrupted=eval_run.error_message)
    if judged:
        eval_run.total_credits_used = (eval_run.total_credits_used or 0) + judged
    results = list((await db.execute(select(EvalCaseResult).where(EvalCaseResult.eval_run_id == eval_run.id))).scalars())
    regressions, _, _ = await compare(db, eval_run, results)
    suite_name = (await db.execute(select(EvalSuite.name).where(EvalSuite.id == eval_run.suite_id))).scalar_one_or_none()
    regressed = sum(1 for v in regressions.values() if v == "regressed")
    tasks.evals._notify_eval_ended(db, eval_run, suite_name or "eval", eval_run.agent_id, regressed=regressed)
    if not eval_run.draft:  # a test of unsaved changes changed nothing
        agent = (await db.execute(select(Agent.org_id, Agent.name).where(Agent.id == eval_run.agent_id))).one_or_none()
        if agent is not None:
            from app.utils.activity import record_activity
            await record_activity(
                db, org_id=agent.org_id, actor_id=eval_run.user_id, event_type="eval.finished", target_type="eval",
                target_id=eval_run.id, target_name=suite_name or "eval", agent_id=eval_run.agent_id,
                summary=f"tested {agent.name} with {suite_name or 'an eval'}: {eval_run.passed or 0} of "
                        f"{eval_run.total_cases or 0} passed",
                metadata={"status": eval_run.status, "passed": eval_run.passed or 0, "failed": eval_run.failed or 0,
                          "total": eval_run.total_cases or 0, "regressed": regressed, "agent": agent.name,
                          "suite_id": eval_run.suite_id})
    # The newest evals of a suite are kept; older ones go with their case
    # results (their runs stay, as any run does).
    old = select(EvalRun.id).where(EvalRun.suite_id == eval_run.suite_id, EvalRun.status.in_(EvalStatus.TERMINAL)) \
        .order_by(EvalRun.created_at.desc()).offset(KEEP_EVALS_PER_SUITE)
    await db.execute(delete(EvalRun).where(EvalRun.id.in_(old.scalar_subquery()), EvalRun.id != eval_run.id))
    try:
        from app.core.metrics import evals_ended_total
        evals_ended_total.labels(status=eval_run.status).inc()
    except Exception:
        pass
    logger.info("eval_done eval=%s status=%s passed=%d failed=%d",
                eval_run.id, eval_run.status, eval_run.passed, eval_run.failed)
    return eval_run.id, eval_run.user_id, eval_run.status


async def _tell_ended(eval_run_id: str, user_id: str, status: str) -> None:
    """The eval's channel and the owner's bell (best effort)."""
    try:
        redis_conn = await tasks.infra._get_redis()
        await tasks.infra._publish(redis_conn, f"user:{user_id}", "eval_done", {"eval_run_id": eval_run_id, "status": status})
    except Exception:
        logger.debug("eval_announce_failed eval=%s", eval_run_id, exc_info=True)


# ── When a case's run ends ───────────────────────────────────


async def on_run_ended(run_id: str) -> None:
    """A case's run has ended: have it scored. A no-op for any other run."""
    async with _session() as db:
        run = (await db.execute(select(Run.origin, Run.parent_run_id, Run.status).where(Run.id == run_id))).one_or_none()
        if run is None or run.origin != tasks.EVAL_ORIGIN or run.parent_run_id is not None:
            return
        if run.status not in RunStatus.TERMINAL:
            return
        is_case = (await db.execute(select(EvalCaseResult.id).where(
            EvalCaseResult.run_id == run_id, EvalCaseResult.status == RUNNING))).scalar_one_or_none()
    if is_case:
        try:
            await asyncio.to_thread(_enqueue, tasks.score_eval_case_task, run_id)
        except Exception:
            logger.warning("eval_score_enqueue_failed run=%s", run_id, exc_info=True)  # the sweep scores it


async def score(run_id: str) -> bool:
    """Score the case whose run this is — once. Returns whether it scored it."""
    from app.core import eval_scoring
    from app.core.llm_router import get_models, get_provider, select_model
    from app.models.user_api_key import UserApiKey
    from app.utils.crypto import decrypt_api_key_async

    async with _session() as db:
        # Claim it: of two scorers, one gets it.
        claimed = (await db.execute(
            update(EvalCaseResult).where(EvalCaseResult.run_id == run_id, EvalCaseResult.status == RUNNING)
            .values(status=SCORING).returning(EvalCaseResult.id))).scalar_one_or_none()
        await db.commit()
        if claimed is None:
            return False
        case = await db.get(EvalCaseResult, claimed)
        run = await db.get(Run, run_id)
        eval_run = await db.get(EvalRun, case.eval_run_id)
        agent = await db.get(Agent, eval_run.agent_id)
        user = await db.get(User, eval_run.user_id)
        db_models = await get_models(db)
        keys: dict[str, str] = {}
        for key in (await db.execute(select(UserApiKey).where(
                UserApiKey.user_id == user.id, UserApiKey.is_active.is_(True)))).scalars().all():
            try:
                keys[key.provider] = await decrypt_api_key_async(key.encrypted_key)
            except Exception:
                logger.warning("eval_decrypt_error eval=%s provider=%s", eval_run.id, key.provider)
        tier = user.tier
        if agent.org_id:
            tier = (await db.execute(select(Organization.tier).where(
                Organization.id == agent.org_id))).scalar_one_or_none() or tier
        # The judge goes by the model the case ran with (the tested one, if unsaved).
        model_preference = (eval_run.draft or {}).get("model_preference") or agent.model_preference
        # What was read stays readable after the session closes; no transaction
        # (or connection) is held while the judge thinks.
        db.expunge_all()

    case_def = case.case_def or {}
    assertions = case_def.get("assertions") or []
    pipeline = run.pipeline or {}
    cost = float(pipeline.get("cost") or 0) if agent.pipeline else float(run.total_cost or 0)
    values: dict[str, Any] = {"total_cost": cost, "duration_ms": run.duration_ms, "output": (run.result or "")[:20000]}
    platform_calls = 0
    if run.status != RunStatus.SUCCESS:
        values.update(status="timeout" if run.status == RunStatus.TIMEOUT else "error", passed=False, score=0.0,
                      judge_reasoning=(run.error_message or "")[:1000] or None)
    else:
        try:
            model = select_model(tier, model_preference, case.input, db_models=db_models)
            judge_model = eval_scoring.pick_judge_model(model, db_models)
            judge_key = keys.get(get_provider(judge_model, db_models))
            fallback = (model, keys.get(get_provider(model, db_models)))
            usage: dict = {}
            details, passed, case_score, reason = await eval_scoring.score_case(
                assertions, case.input, run, judge_model=judge_model, judge_key=judge_key, fallback=fallback,
                usage=usage, scope=eval_run.user_id)
            # What the platform paid for: calls on its own key (the user's key pays its own).
            platform_calls = 0 if judge_key else usage.get("calls", 0)
            values.update(status="success", passed=passed, score=round(case_score, 3),
                          judge_reasoning=reason, assertions=details)
        except Exception:
            logger.error("eval_scoring_error eval=%s case=%d", eval_run.id, case.case_index, exc_info=True)
            values.update(status="error", passed=False, score=0.0, judge_reasoning="Scoring failed")

    stop = None if run.status == RunStatus.SUCCESS else next(
        (msg for marker, msg in _STOPPING_ERRORS if marker in (run.error_message or "")), None)
    async with _session() as db:
        await db.execute(update(EvalCaseResult).where(
            EvalCaseResult.id == case.id, EvalCaseResult.status == SCORING).values(**values))
        done = await _count(db, eval_run.id, *SCORED)
        await db.execute(update(EvalRun).where(EvalRun.id == eval_run.id).values(
            completed_cases=done, judge_calls=EvalRun.judge_calls + platform_calls,
            **({"error_message": stop} if stop else {})))
        await db.commit()
    try:
        from app.core.metrics import eval_cases_total
        eval_cases_total.labels(status=values["status"], passed=str(bool(values.get("passed"))).lower()).inc()
    except Exception:
        pass
    await nudge(eval_run.id)
    return True


# ── Repair ───────────────────────────────────────────────────


async def sweep() -> int:
    """Repair what a dead worker or a lost task left behind. Returns how many cases it touched."""
    now = datetime.now(timezone.utc)
    async with _session() as db:
        # Cases whose run ended without being scored.
        ended = (await db.execute(
            select(EvalCaseResult.run_id).join(Run, Run.id == EvalCaseResult.run_id)
            .where(EvalCaseResult.status == RUNNING, Run.status.in_(RunStatus.TERMINAL)).limit(500)
        )).scalars().all()
        # Cases a scorer claimed and then died on. (Only the few open cases are
        # looked at, each against its own run by primary key — never the whole
        # runs table.)
        stuck = (await db.execute(
            update(EvalCaseResult).where(
                EvalCaseResult.status == SCORING,
                exists().where(Run.id == EvalCaseResult.run_id, Run.completed_at < now - SCORING_STALE),
            ).values(status=RUNNING).returning(EvalCaseResult.run_id))).scalars().all()
        # Cases whose run is gone.
        lost = (await db.execute(
            update(EvalCaseResult).where(
                EvalCaseResult.status == RUNNING,
                ~exists().where(Run.id == EvalCaseResult.run_id),
            ).values(status="error", judge_reasoning="The run of this case no longer exists")
            .returning(EvalCaseResult.id))).scalars().all()
        await db.commit()
        open_evals = (await db.execute(
            select(EvalRun.id).where(
                EvalRun.status.in_(EvalStatus.ACTIVE)
                | ((EvalRun.status == EvalStatus.CANCELLED) & EvalRun.completed_at.is_(None))
            ).order_by(EvalRun.created_at).limit(200))).scalars().all()

    # Scored by the scoring workers, not here: a judge can take seconds per
    # case, and the sweep must stay short.
    for run_id in [*ended, *stuck]:
        try:
            await asyncio.to_thread(_enqueue, tasks.score_eval_case_task, run_id)
        except Exception:
            logger.warning("eval_sweep_score_enqueue_failed run=%s", run_id, exc_info=True)
    for eval_run_id in open_evals:
        try:
            await advance(eval_run_id)
        except Exception:
            logger.warning("eval_sweep_advance_failed eval=%s", eval_run_id, exc_info=True)
    repaired = len(ended) + len(stuck) + len(lost)
    if repaired:
        try:
            from app.core.metrics import eval_sweep_repairs_total
            eval_sweep_repairs_total.inc(repaired)
        except Exception:
            pass
        logger.warning("eval_sweep_repaired cases=%d", repaired)
    return repaired


# ── Running by itself after a change to the agent ─────────────

# Wait this long after a save: several saves in a row make one eval (of the last).
AUTO_RUN_DELAY_SECONDS = 60


async def schedule_auto_run(db: AsyncSession, agent: Any) -> None:
    """The agent just got a new version: if a suite of it runs by itself,
    have it run (best effort — never fails the save)."""
    try:
        wanted = (await db.execute(select(exists().where(
            EvalSuite.agent_id == agent.id, EvalSuite.auto_run.is_(True))))).scalar()
        if not wanted:
            return
        await asyncio.to_thread(tasks.auto_eval_task.apply_async, args=[agent.id, agent.version],
                                countdown=AUTO_RUN_DELAY_SECONDS)
    except Exception:
        logger.warning("eval_auto_run_schedule_failed agent=%s", getattr(agent, "id", "?"), exc_info=True)


async def auto_run(agent_id: str, version: int) -> int:
    """Start the auto-run suites of an agent, if *version* is still its latest
    (a newer save scheduled its own). Returns how many evals started."""
    from fastapi import HTTPException

    from app.api.v1.eval_harness import start_eval
    from app.core.agent_access import plan_of
    from app.models.notification import Notification
    started = 0
    async with _session() as db:
        agent = await db.get(Agent, agent_id)
        if agent is None or not agent.is_active or agent.version != version:
            return 0
        suite_ids = (await db.execute(select(EvalSuite.id).where(
            EvalSuite.agent_id == agent_id, EvalSuite.auto_run.is_(True)).order_by(EvalSuite.created_at))).scalars().all()
        for suite_id in suite_ids:
            suite = await db.get(EvalSuite, suite_id)
            if suite is None:
                continue
            user = await db.get(User, suite.user_id)
            # The plan the agent's runs go by (its organization's), like every check of start_eval.
            if user is None or not user.is_active or await plan_of(db, agent, user) == "free":
                continue
            # (A refusal rolls back, which expires what was read: keep what the notice needs.)
            user_id, suite_name = user.id, suite.name
            try:
                await start_eval(db, suite, user)
                started += 1
            except HTTPException as exc:
                await db.rollback()
                detail = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
                if detail.get("code") == "EVAL_ALREADY_RUNNING":
                    continue
                db.add(Notification(user_id=user_id, agent_id=agent_id, event="eval_failed",
                                    title=f"Eval '{suite_name[:80]}' didn't run after the change"[:200],
                                    body=str(detail.get("message") or "It was refused.")[:500]))
                await db.commit()
    if started:
        logger.info("eval_auto_run agent=%s version=%d started=%d", agent_id, version, started)
    return started
