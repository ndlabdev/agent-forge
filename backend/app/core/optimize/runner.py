"""One optimization pass: baseline → diagnose → propose → evaluate → confirm →
recommend. See docs/features/auto-optimize.md for the reasoning.

Replays run the agent's real engine on a detached copy of the agent with the
candidate prompt (nothing is written to the agent), with side-effect tools
dry-run, and without creating Run rows (they'd pollute history and stats).
Credits: the worst case is reserved up front and settled to what was used.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm.attributes import flag_modified

from app.config import get_settings
from app.core import eval_scoring, llm_router
from app.core.optimize import edits as edits_mod
from app.core.optimize import prompts
from app.core.optimize.collect import MIN_FIX, collect
from app.core.providers.errors import QuotaExhaustedError, quota_exhausted, sanitize_error
from app.core.research.llm import parse_json
from app.models.agent import Agent
from app.models.agent_optimization import AgentOptimization, OptimizationStatus
from app.models.credit_transaction import CreditTransaction
from app.models.notification import Notification
from app.models.organization import Organization
from app.models.run import Run, RunStatus
from app.models.user import User
from app.models.user_api_key import UserApiKey

logger = logging.getLogger(__name__)

CANDIDATES = 2
CONFIRM_MAX = 6          # changed cases re-checked per candidate
CONCURRENCY = 2
WALL_BUDGET_SECONDS = 2_700
OPTIMIZER_CALLS = 2
DAILY_LIMIT = 5
_OUTPUT_CHARS = 3_000
_MAX_CAUSES = 4


class OptimizeError(RuntimeError):
    """Ends the pass with a message the user can act on."""


def max_replays(n_cases: int) -> int:
    """Worst case: baseline + every candidate on every case + confirmations."""
    confirm = CONFIRM_MAX * CANDIDATES
    return n_cases * (1 + CANDIDATES) + confirm + min(n_cases, confirm)


def typical_replays(n_cases: int) -> int:
    return n_cases * (1 + CANDIDATES) + 4


@dataclass
class Ctx:
    opt_id: str
    agent_id: str
    user: User
    org: Organization | None
    tier: str
    agent_model: str
    agent_key: str | None
    judge_model: str
    judge_key: str | None
    optimizer_model: str
    optimizer_key: str | None
    replay_credits: int
    call_credits: int
    sessions: async_sessionmaker
    deadline: float
    used: int = 0
    cost: float = 0.0
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


# ── setup ────────────────────────────────────────────────────


async def byok_keys(db: AsyncSession, user_id: str) -> dict[str, str]:
    from app.utils.crypto import decrypt_api_key_async
    out: dict[str, str] = {}
    for k in (
        await db.execute(select(UserApiKey).where(UserApiKey.user_id == user_id, UserApiKey.is_active.is_(True)))
    ).scalars().all():
        try:
            out[k.provider] = await decrypt_api_key_async(k.encrypted_key)
        except Exception:
            logger.warning("optimize_decrypt_error user=%s provider=%s", user_id, k.provider)
    return out


async def billing_pool(db: AsyncSession, agent: Agent, user: User) -> tuple[Organization | None, str]:
    org = None
    if agent.org_id:
        org = (
            await db.execute(select(Organization).where(Organization.id == agent.org_id, Organization.is_active.is_(True)))
        ).scalar_one_or_none()
    return org, (org.tier if org else user.tier)


async def models_for(db: AsyncSession, agent: Agent, tier: str, keys: dict[str, str]) -> dict[str, Any]:
    """Agent / judge / optimizer models, their keys and per-call credits."""
    db_models = await llm_router.get_models(db)
    agent_model = llm_router.select_model(tier, agent.model_preference, agent.system_prompt[:600], db_models=db_models)
    judge_model = eval_scoring.pick_judge_model(agent_model, db_models)
    configured = get_settings().OPTIMIZER_MODEL
    optimizer_model = configured if configured and configured in db_models else agent_model

    def key(model: str) -> str | None:
        return keys.get(llm_router.get_provider(model, db_models))

    return {
        "agent_model": agent_model, "agent_key": key(agent_model),
        "judge_model": judge_model, "judge_key": key(judge_model),
        "optimizer_model": optimizer_model, "optimizer_key": key(optimizer_model),
        "replay_credits": 0 if key(agent_model) else llm_router.get_credit_cost(agent_model, db_models),
        "call_credits": 0 if key(optimizer_model) else llm_router.get_credit_cost(optimizer_model, db_models),
    }


def credit_estimate(n_cases: int, m: dict[str, Any]) -> dict[str, int]:
    calls = OPTIMIZER_CALLS * m["call_credits"]
    return {"typical": typical_replays(n_cases) * m["replay_credits"] + calls,
            "max": max_replays(n_cases) * m["replay_credits"] + calls}


# ── credits ──────────────────────────────────────────────────


def _pool(ctx_org: Organization | None) -> tuple[type, str | None]:
    return (Organization, ctx_org.id) if ctx_org else (User, None)


async def reserve(db: AsyncSession, opt: AgentOptimization, user: User, org: Organization | None,
                  amount: int, agent_name: str) -> bool:
    if amount <= 0:
        return True
    pool, org_id = _pool(org)
    pool_id = org.id if org else user.id
    row = (
        await db.execute(
            update(pool).where(pool.id == pool_id, pool.credits >= amount)
            .values(credits=pool.credits - amount).returning(pool.credits)
        )
    ).fetchone()
    if row is None:
        return False
    db.add(CreditTransaction(
        user_id=user.id, org_id=org_id, type="reservation", amount=-amount, balance_after=row[0],
        description=f"Auto-Optimize: {agent_name[:150]}", reference_id=f"optimize:{opt.id}",
    ))
    opt.credits_reserved = amount
    return True


async def settle(db: AsyncSession, opt: AgentOptimization) -> None:
    """Charge what was used, give back the rest of the reservation. Idempotent."""
    txn = (
        await db.execute(
            select(CreditTransaction).where(
                CreditTransaction.reference_id == f"optimize:{opt.id}", CreditTransaction.type == "reservation",
            )
        )
    ).scalar_one_or_none()
    if not txn:
        return
    used = max(0, min(opt.credits_used or 0, opt.credits_reserved or 0))
    refund = (opt.credits_reserved or 0) - used
    claim = await db.execute(
        update(CreditTransaction).where(CreditTransaction.id == txn.id, CreditTransaction.type == "reservation")
        .values(type="deduction" if used else "refund").returning(CreditTransaction.id)
    )
    if claim.fetchone() is None:
        return
    balance = txn.balance_after
    if refund > 0:
        pool = Organization if txn.org_id else User
        pool_id = txn.org_id or txn.user_id
        balance = (
            await db.execute(
                update(pool).where(pool.id == pool_id).values(credits=pool.credits + refund).returning(pool.credits)
            )
        ).scalar_one()
    # Fully returned: kept as the reserved amount with type "refund", like a
    # failed run's reservation (see workers.tasks.credits._release_credits).
    await db.execute(
        update(CreditTransaction).where(CreditTransaction.id == txn.id)
        .values(amount=-used if used else txn.amount, balance_after=balance)
    )


# ── LLM calls ────────────────────────────────────────────────


async def _call(model: str, key: str | None, system: str, user: str, max_tokens: int,
                output_schema: dict | None = None) -> Any:
    """One completion with short retries; a used-up quota ends the pass."""
    from app.core.circuit_breaker import CircuitOpenError
    from app.core.embeddings import is_retryable

    for attempt in range(4):
        try:
            return await llm_router.call_llm(
                model=model, system_prompt=system, messages=[{"role": "user", "content": user}],
                max_tokens=max_tokens, api_key=key, output_schema=output_schema,
            )
        except Exception as exc:
            quota = quota_exhausted(exc)
            if quota:
                raise QuotaExhaustedError(quota) from exc
            transient = isinstance(exc, CircuitOpenError) or is_retryable(exc)
            if not transient or attempt == 3:
                raise
            await asyncio.sleep(max((5, 15, 30)[min(attempt, 2)], getattr(exc, "retry_after", 0) or 0))
    raise RuntimeError("unreachable")  # pragma: no cover


async def judge(ctx: Ctx, criteria: str, task: str, output: str) -> tuple[bool | None, float, str]:
    """(passed, score, reason); passed None when the judge gave no verdict."""
    # The same judging as evals: the answer between unguessable markers, the
    # verdict as structured output (core/eval_scoring.py).
    user = eval_scoring.judge_prompt(criteria, task, output)
    try:
        resp = await _call(ctx.judge_model, ctx.judge_key, eval_scoring._JUDGE_SYSTEM, user, 300,
                           output_schema=eval_scoring.judge_schema_for(ctx.judge_model))
    except QuotaExhaustedError:
        raise
    except Exception as exc:
        return None, 0.0, f"judge call failed ({type(exc).__name__})"
    passed, score, reason = eval_scoring._parse_judge(resp.text or "")
    if reason == "judge returned unparseable output":
        return None, 0.0, reason
    return passed, score, reason


async def settle_judge(ctx: Ctx) -> None:
    """Pick the judge once, before anything is scored: free-tier quotas are
    per model, so the cheap judge model can be used up while the agent's model
    works. Then the agent's model judges the whole pass — one judge for every
    comparison (switching midway would compare scores of two judges)."""
    if ctx.judge_model == ctx.agent_model:
        return
    try:
        await _call(ctx.judge_model, ctx.judge_key, "Reply with OK.", "OK?", 16)
    except QuotaExhaustedError:
        logger.info("optimize_judge_fallback opt=%s from=%s to=%s", ctx.opt_id, ctx.judge_model, ctx.agent_model)
        ctx.judge_model, ctx.judge_key = ctx.agent_model, ctx.agent_key
    except Exception:
        pass  # other errors surface on the real calls


async def _optimizer_json(ctx: Ctx, system: str, user: str, max_tokens: int) -> Any:
    for _ in range(2):
        resp = await _call(ctx.optimizer_model, ctx.optimizer_key, system, user, max_tokens)
        async with ctx.lock:
            ctx.used += ctx.call_credits
            ctx.cost += llm_router.estimate_cost(ctx.optimizer_model, resp.input_tokens or 0, resp.output_tokens or 0)
        data = parse_json(resp.text or "")
        if isinstance(data, dict):
            return data
        logger.warning("optimize_unparseable opt=%s model=%s out_tokens=%s stop=%s text=%r", ctx.opt_id,
                       ctx.optimizer_model, resp.output_tokens, getattr(resp, "stop_reason", None), (resp.text or "")[:500])
    return None


# ── replay + score ───────────────────────────────────────────


async def replay(ctx: Ctx, prompt: str, case: dict) -> dict:
    """Run the agent on the case's task with *prompt*. Never writes the agent,
    never creates a Run row; side-effect tools are dry runs."""
    from app.core.engine import AgentEngine

    if time.monotonic() > ctx.deadline:
        raise OptimizeError("The optimization ran out of time; nothing was changed.")
    async with ctx.sessions() as db:
        agent = await db.get(Agent, ctx.agent_id)
        if agent is None:
            raise OptimizeError("The agent was deleted.")
        db.expunge(agent)  # REL-6: the prompt override stays in memory
        agent.system_prompt = prompt
        run = Run(id=str(uuid.uuid4()), agent_id=agent.id, user_id=ctx.user.id, task=case["task"],
                  status=RunStatus.RUNNING, mode="standard", depth=0, debug_mode=False)
        try:
            result = await AgentEngine().run(
                agent=agent, run=run, user_tier=ctx.tier, db=db, emit=None, user_api_key=ctx.agent_key,
                history=case.get("history") or None, dry_run_tools=True,
            )
        except QuotaExhaustedError:
            raise
        except Exception as exc:
            quota = quota_exhausted(exc)
            if quota:
                raise QuotaExhaustedError(quota) from exc
            # Not charged: a failed run is refunded everywhere else too.
            logger.warning("optimize_replay_failed opt=%s case=%s err=%s", ctx.opt_id, case.get("id"),
                           type(exc).__name__, exc_info=True)
            return {"error": sanitize_error(exc, is_byok=bool(ctx.agent_key))[:300]}
        finally:
            await db.rollback()
    async with ctx.lock:
        ctx.used += ctx.replay_credits
        ctx.cost += float(result.total_cost or 0)
    calls = [c for s in result.steps or [] for c in s.get("tool_calls") or []]
    return {
        "output": result.result or "", "steps": result.steps, "sources": result.sources or [],
        "tools": [c["name"] for c in calls],
        "dry_run": sorted({c["name"] for c in calls if str(c.get("result", "")).startswith("[dry run]")}),
    }


def _reason_text(case: dict) -> str:
    text = prompts.REASONS.get(case.get("reason") or "", "")
    out = f" because {text}" if text else ""
    if case.get("comment"):
        out += f' (the user said: "{case["comment"]}")'
    return out


async def score(ctx: Ctx, case: dict, rep: dict) -> dict:
    """→ {passed, score, detail, output, tools, dry_run} or {error}."""
    if rep.get("error"):
        return {"passed": None, "error": rep["error"]}
    output = rep["output"]
    base = {"output": output[:_OUTPUT_CHARS], "tools": rep["tools"][:20], "dry_run": rep["dry_run"]}
    if case["source"] == "rating":
        template = prompts.FIX_CRITERIA if case["kind"] == "fix" else prompts.KEEP_CRITERIA
        criteria = template.format(reason=_reason_text(case), reference=case.get("reference") or "")
        passed, sc, reason = await judge(ctx, criteria, case["task"], output)
        if passed is None:
            return {**base, "passed": None, "error": reason}
        return {**base, "passed": passed, "score": round(sc, 3), "detail": reason}
    details, total, all_pass = [], 0.0, True
    for a in case["assertions"]:
        atype = a.get("type")
        if atype == "judge":
            p, sc, detail = await judge(ctx, a.get("criteria", ""), case["task"], output)
            if p is None:
                return {**base, "passed": None, "error": detail}
        elif atype in eval_scoring.SOURCE_ASSERTIONS:
            p, detail = eval_scoring.evaluate_source(
                atype, a.get("value", ""), retrieved=eval_scoring.retrieved_sources(rep["steps"]), cited=rep["sources"],
            )
            sc = 1.0 if p else 0.0
        else:
            p, detail = eval_scoring.evaluate_deterministic(atype, a.get("value", ""), output)
            sc = 1.0 if p else 0.0
        details.append(f"{atype}: {'pass' if p else 'fail'} — {detail}"[:300])
        total += sc
        all_pass = all_pass and p
    return {**base, "passed": all_pass, "score": round(total / len(case["assertions"]), 3),
            "detail": "; ".join(details)[:1_000]}


async def run_all(ctx: Ctx, prompt: str, cases: list[dict], on_done: Callable) -> dict[str, dict]:
    sem = asyncio.Semaphore(CONCURRENCY)

    async def one(case: dict) -> tuple[str, dict]:
        async with sem:
            res = await score(ctx, case, await replay(ctx, prompt, case))
        await on_done()
        return case["id"], res

    # A TaskGroup cancels the other replays when one ends the pass (a used-up
    # quota, the time budget) — gather would leave them running.
    try:
        async with asyncio.TaskGroup() as tg:
            tasks = [tg.create_task(one(c)) for c in cases]
    except ExceptionGroup as eg:
        raise eg.exceptions[0] from None
    return dict(t.result() for t in tasks)


# ── diagnose / propose ───────────────────────────────────────


def _failure_block(case: dict, res: dict) -> str:
    why = res.get("detail") or ""
    if case["source"] == "rating":
        why = f"The user rated this kind of answer as bad{_reason_text(case)}. Judge: {why}"
    return (f'<case id="{case["id"]}">\nTASK: {case["task"][:1_500]}\n'
            f'ANSWER WITH THE CURRENT PROMPT: {res.get("output", "")[:1_500]}\nWHY IT FAILED: {why[:600]}\n</case>')


async def diagnose(ctx: Ctx, prompt: str, failures: list[tuple[dict, dict]], passes: list[dict]) -> dict:
    user = (
        f"CURRENT SYSTEM PROMPT:\n<system_prompt>\n{prompt}\n</system_prompt>\n\nFAILED CASES:\n"
        + "\n".join(_failure_block(c, r) for c, r in failures)
        + "\n\nHANDLED WELL (do not break these):\n"
        + ("\n".join(f'<case id="{c["id"]}">TASK: {c["task"][:300]}</case>' for c in passes[:8]) or "(none)")
    )
    data = await _optimizer_json(ctx, prompts.DIAGNOSE.format(max_causes=_MAX_CAUSES), user, 1_800)
    if not data:
        raise OptimizeError("The optimizer model's reply couldn't be read, so the pass stopped before changing "
                            "anything. Please try again.")
    ids = {c["id"] for c, _ in failures}
    causes = []
    for c in (data.get("causes") or [])[:_MAX_CAUSES]:
        if isinstance(c, dict) and c.get("title"):
            causes.append({"title": str(c["title"])[:120], "explanation": str(c.get("explanation") or "")[:600],
                           "cases": [x for x in c.get("cases") or [] if x in ids][:8],
                           "hint": str(c.get("hint") or "")[:300]})
    suggestions = [
        {"type": str(s.get("type") or "other")[:20], "text": str(s.get("text") or "")[:300]}
        for s in (data.get("suggestions") or [])[:5] if isinstance(s, dict) and s.get("text")
    ]
    # No prompt-related cause is a valid finding (e.g. the agent lacks data):
    # the caller ends the pass with the suggestions instead of failing it.
    return {"causes": causes, "suggestions": suggestions}


async def propose(ctx: Ctx, prompt: str, diagnosis: dict, failures: list[tuple[dict, dict]],
                  corpus: set) -> list[dict]:
    limit = edits_mod.max_prompt_chars(prompt)
    user = (
        f"CURRENT SYSTEM PROMPT:\n<system_prompt>\n{prompt}\n</system_prompt>\n\n"
        f"ROOT CAUSES:\n{json.dumps(diagnosis['causes'], ensure_ascii=False, indent=1)}\n\nFAILED CASES:\n"
        + "\n".join(_failure_block(c, r) for c, r in failures)
    )
    data = await _optimizer_json(ctx, prompts.PROPOSE.format(max_chars=limit), user, 6_000)
    out: list[dict] = []
    seen = {prompt.strip()}
    for raw in ((data or {}).get("candidates") or [])[:CANDIDATES]:
        if not isinstance(raw, dict):
            continue
        new_prompt, applied, dropped = edits_mod.apply_edits(prompt, raw.get("edits") or [], corpus)
        cand = {"strategy": str(raw.get("strategy") or "")[:20], "summary": str(raw.get("summary") or "")[:300],
                "prompt": new_prompt, "edits": applied, "dropped": dropped}
        if not applied:
            cand["rejected"] = "no edit could be applied"
        elif len(new_prompt) > limit:
            cand["rejected"] = f"the revised prompt is too long ({len(new_prompt)} > {limit} characters)"
        elif new_prompt.strip() in seen:
            cand["rejected"] = "same as another prompt"
        seen.add(new_prompt.strip())
        out.append(cand)
    return out


# ── decide ───────────────────────────────────────────────────


def changed_cases(baseline: dict[str, dict], results: dict[str, dict]) -> list[str]:
    """Cases whose outcome differs; regressions first (they matter most)."""
    changed = [cid for cid, r in results.items()
               if r.get("passed") is not None and baseline.get(cid, {}).get("passed") is not None
               and r["passed"] != baseline[cid]["passed"]]
    return sorted(changed, key=lambda cid: (not baseline[cid]["passed"], cid))


def tally(cand: dict, baseline: dict[str, dict]) -> None:
    """fixed / regressed count only changes that held on the second run; a
    regression that couldn't be re-checked counts (be conservative)."""
    fixed = regressed = noise = 0
    for cid in changed_cases(baseline, cand["results"]):
        verdict = cand["results"][cid].get("confirmed")
        was_pass = baseline[cid]["passed"]
        if verdict is True:
            fixed += 0 if was_pass else 1
            regressed += 1 if was_pass else 0
        elif verdict is None and was_pass:
            regressed += 1
        else:
            noise += 1
    cand.update(fixed=fixed, regressed=regressed, noise=noise, score=fixed - 2 * regressed,
                errors=sum(1 for r in cand["results"].values() if r.get("passed") is None))


def recommend(candidates: list[dict]) -> int | None:
    ok = [(i, c) for i, c in enumerate(candidates)
          if not c.get("rejected") and c.get("fixed", 0) >= 1 and c.get("regressed", 0) == 0]
    if not ok:
        return None
    return min(ok, key=lambda ic: (-ic[1]["score"], len(ic[1]["prompt"])))[0]


# ── orchestration ────────────────────────────────────────────


async def execute(opt_id: str, sessions: async_sessionmaker) -> None:
    async with sessions() as db:
        opt = await db.get(AgentOptimization, opt_id)
        if not opt or opt.status != OptimizationStatus.QUEUED:
            return  # idempotent on a retried task
        agent = await db.get(Agent, opt.agent_id)
        user = await db.get(User, opt.user_id)
        opt.status, opt.started_at, opt.phase = OptimizationStatus.RUNNING, datetime.now(timezone.utc), "collect"
        await db.commit()
        ctx: Ctx | None = None
        try:
            if not agent or not user:
                raise OptimizeError("The agent no longer exists.")
            org, tier = await billing_pool(db, agent, user)
            m = await models_for(db, agent, tier, await byok_keys(db, user.id))
            opt.agent_model, opt.judge_model, opt.optimizer_model = m["agent_model"], m["judge_model"], m["optimizer_model"]
            ctx = Ctx(opt_id=opt.id, agent_id=agent.id, user=user, org=org, tier=tier, sessions=sessions,
                      deadline=time.monotonic() + WALL_BUDGET_SECONDS,
                      **{k: m[k] for k in ("agent_model", "agent_key", "judge_model", "judge_key", "optimizer_model",
                                           "optimizer_key", "replay_credits", "call_credits")})
            await _run(db, opt, agent, ctx)
        except Exception as exc:
            if isinstance(exc, (OptimizeError, QuotaExhaustedError)):
                message = str(exc)
            else:
                logger.error("optimize_failed opt=%s", opt_id, exc_info=True)
                message = sanitize_error(exc)
            await db.rollback()
            opt = await db.get(AgentOptimization, opt_id)
            if opt.status != OptimizationStatus.DISCARDED:
                opt.status = OptimizationStatus.FAILED
                opt.error_message = message[:1_000]
                _notify(db, opt, failed=True)
        finally:
            if ctx is not None:
                opt.credits_used = ctx.used
                opt.total_cost = round(ctx.cost, 6)
            opt.completed_at = datetime.now(timezone.utc)
            await settle(db, opt)
            await db.commit()


async def _stopped(db: AsyncSession, opt_id: str) -> bool:
    status = (await db.execute(
        select(AgentOptimization.status).where(AgentOptimization.id == opt_id)
    )).scalar_one_or_none()
    return status == OptimizationStatus.DISCARDED


async def _run(db: AsyncSession, opt: AgentOptimization, agent: Agent, ctx: Ctx) -> None:
    cases = await collect(db, agent, opt.user_id)
    opt.cases = cases
    if sum(1 for c in cases if c["kind"] == "fix") < MIN_FIX:
        raise OptimizeError(f"Needs at least {MIN_FIX} thumbs-down runs or failing eval cases to learn from.")
    if not await reserve(db, opt, ctx.user, ctx.org, max_replays(len(cases)) * ctx.replay_credits
                         + OPTIMIZER_CALLS * ctx.call_credits, agent.name):
        raise OptimizeError("Not enough credits for this optimization.")
    await db.commit()

    progress = {"done": 0, "total": len(cases)}

    async def phase(name: str, total: int | None = None) -> None:
        if await _stopped(db, opt.id):
            raise OptimizeError("Stopped.")
        opt.phase = name
        if total is not None:
            progress.update(done=0, total=total)
        opt.progress = dict(progress)
        opt.credits_used = ctx.used
        await db.commit()

    async def tick() -> None:
        # Replays use their own sessions; this one only records progress
        # (serialized: an AsyncSession isn't safe for concurrent use).
        async with ctx.lock:
            progress["done"] += 1
            opt.progress = dict(progress)
            opt.credits_used = ctx.used
            await db.commit()

    by_id = {c["id"]: c for c in cases}
    prompt = opt.base_prompt
    await settle_judge(ctx)
    opt.judge_model = ctx.judge_model

    # 1. the current prompt, fresh: old answers came from older prompts and older web data
    await phase("baseline", len(cases))
    baseline = await run_all(ctx, prompt, cases, tick)
    opt.baseline = baseline
    failures = [(by_id[cid], r) for cid, r in baseline.items() if r.get("passed") is False]
    passes = [by_id[cid] for cid, r in baseline.items() if r.get("passed") is True]
    if all(r.get("passed") is None for r in baseline.values()):
        raise OptimizeError("No test case could be run: " + next(iter(baseline.values())).get("error", ""))
    if not failures:
        await phase("done")
        opt.candidates, opt.status = [], OptimizationStatus.READY
        opt.summary = "With the current prompt the agent already passes every test case — nothing to fix."
        _notify(db, opt)
        return

    # 2–3. why it fails, and what to change
    await phase("diagnose")
    opt.diagnosis = await diagnose(ctx, prompt, failures, passes)
    if not opt.diagnosis["causes"]:
        await phase("done")
        opt.candidates, opt.status = [], OptimizationStatus.READY
        opt.summary = ("These failures don't look fixable by changing the prompt"
                       + (" — see the suggestions." if opt.diagnosis["suggestions"] else "."))
        _notify(db, opt)
        return
    await phase("propose")
    corpus = edits_mod.case_corpus(
        [c["task"] for c in cases] + [c.get("reference") or "" for c in cases]
        + [r.get("output") or "" for r in baseline.values()]
        + [str(a.get("value") or "") for c in cases for a in c.get("assertions") or []]
    )
    candidates = await propose(ctx, prompt, opt.diagnosis, failures, corpus)
    opt.candidates = candidates
    live = [c for c in candidates if not c.get("rejected")]
    scored_cases = [c for c in cases if baseline[c["id"]].get("passed") is not None]

    # 4. every case with every candidate
    await phase("evaluate", len(scored_cases) * len(live))
    for cand in live:
        cand["results"] = await run_all(ctx, cand["prompt"], scored_cases, tick)
    opt.candidates = [dict(c) for c in candidates]
    flag_modified(opt, "candidates")

    # 5. re-check changed outcomes (LLM answers vary run to run)
    todo = {id(c): changed_cases(baseline, c["results"])[:CONFIRM_MAX] for c in live}
    await phase("confirm", sum(len(v) for v in todo.values()) + len({x for v in todo.values() for x in v}))
    rebase = await run_all(ctx, prompt, [by_id[x] for x in sorted({x for v in todo.values() for x in v})], tick)
    for cand in live:
        again = await run_all(ctx, cand["prompt"], [by_id[x] for x in todo[id(cand)]], tick)
        for cid, second in again.items():
            first, b2 = cand["results"][cid], rebase.get(cid, {})
            first["confirmed"] = (second.get("passed") == first["passed"]
                                  and b2.get("passed") == baseline[cid]["passed"])
    for cand in live:
        tally(cand, baseline)

    # 6.
    await phase("done")
    opt.candidates = [dict(c) for c in candidates]
    flag_modified(opt, "candidates")
    opt.recommended = recommend(candidates)
    opt.status = OptimizationStatus.READY
    opt.summary = _summary(candidates, opt.recommended, len(failures))
    _notify(db, opt)


def _summary(candidates: list[dict], rec: int | None, n_fail: int) -> str:
    if rec is not None:
        c = candidates[rec]
        return (f"The {c['strategy']} revision fixes {c['fixed']} of {n_fail} failing cases "
                f"(confirmed on a second run) with no regressions.")
    best = max((c for c in candidates if "fixed" in c), key=lambda c: c["score"], default=None)
    if best is None:
        return "No usable revision could be produced."
    if best["regressed"]:
        return (f"Not recommended: the best revision fixes {best['fixed']} case(s) but makes "
                f"{best['regressed']} worse. Review the cases before applying anything.")
    return "No revision reliably fixed the failing cases (changes didn't hold on a second run)."


def _notify(db: AsyncSession, opt: AgentOptimization, failed: bool = False) -> None:
    db.add(Notification(
        user_id=opt.user_id, agent_id=opt.agent_id,
        event="optimization_failed" if failed else "optimization_ready",
        title="Optimization failed" if failed else "Optimization results are ready",
        body=(opt.error_message or "")[:300] if failed else (opt.summary or "")[:300],
    ))
