"""Auto-Optimize entry points used by the API: preview (what a pass would
learn from, and cost), start, apply, discard."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import agent_history
from app.core.optimize import runner
from app.core.optimize.collect import MIN_FIX, collect
from app.models.agent import Agent
from app.models.agent_optimization import AgentOptimization, OptimizationStatus
from app.models.user import User
from app.tools.dry_run import READ_ONLY_TOOLS

PLANS = ("pro", "business")
# A pass is bounded by runner.WALL_BUDGET_SECONDS; one still "active" well
# after that lost its worker.
_STALE_AFTER = timedelta(seconds=runner.WALL_BUDGET_SECONDS + 1_800)


class OptimizeConflict(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


async def expire_stale(db: AsyncSession, agent_id: str) -> None:
    cutoff = datetime.now(timezone.utc) - _STALE_AFTER
    for opt in (
        await db.execute(
            select(AgentOptimization).where(
                AgentOptimization.agent_id == agent_id,
                AgentOptimization.status.in_(OptimizationStatus.ACTIVE),
                AgentOptimization.created_at < cutoff,
            )
        )
    ).scalars().all():
        opt.status, opt.error_message = OptimizationStatus.FAILED, "The optimization stopped unexpectedly."
        opt.completed_at = datetime.now(timezone.utc)
        await runner.settle(db, opt)
    await db.commit()


async def preview(db: AsyncSession, agent: Agent, user: User) -> dict:
    await expire_stale(db, agent.id)
    org, tier = await runner.billing_pool(db, agent, user)
    cases = await collect(db, agent, user.id)
    n_fix = sum(1 for c in cases if c["kind"] == "fix")
    n_keep = len(cases) - n_fix
    m = await runner.models_for(db, agent, tier, await runner.byok_keys(db, user.id))
    credits = runner.credit_estimate(len(cases), m)
    balance = org.credits if org else user.credits
    active = (
        await db.execute(
            select(AgentOptimization.id).where(
                AgentOptimization.agent_id == agent.id, AgentOptimization.status.in_(OptimizationStatus.ACTIVE),
            ).limit(1)
        )
    ).scalar_one_or_none()
    today = (
        await db.execute(
            select(func.count()).select_from(AgentOptimization).where(
                AgentOptimization.user_id == user.id,
                AgentOptimization.created_at >= datetime.now(timezone.utc) - timedelta(days=1),
            )
        )
    ).scalar() or 0

    blockers: list[dict] = []
    if tier not in PLANS:
        blockers.append({"code": "PLAN", "message": "Auto-Optimize requires a Pro or Business plan."})
    if agent.prompt_template_id:
        blockers.append({"code": "PROMPT_TEMPLATE", "message": (
            "This agent's instructions come from a Prompt Library prompt — improve them there, "
            "or detach it (Configuration tab) to optimize them here.")})
    if active:
        blockers.append({"code": "ALREADY_RUNNING", "message": "An optimization of this agent is already running."})
    if today >= runner.DAILY_LIMIT:
        blockers.append({"code": "DAILY_LIMIT", "message": f"At most {runner.DAILY_LIMIT} optimizations per day."})
    if n_fix < MIN_FIX:
        blockers.append({"code": "NOT_ENOUGH_FAILURES", "message": (
            f"Needs at least {MIN_FIX} examples of what goes wrong: thumbs-down runs or failing eval cases "
            f"(found {n_fix}).")})
    if credits["max"] > balance:
        blockers.append({"code": "CREDITS", "message": (
            f"Needs up to {credits['max']} credits (unused credits are returned); you have {balance}.")})

    warnings: list[str] = []
    if n_keep == 0:
        warnings.append("No thumbs-up runs or passing eval cases: the check for regressions has nothing to protect.")
    dry = sorted({t for t in agent.tools or [] if t not in READ_ONLY_TOOLS})
    if dry:
        warnings.append("These tools don't run during the test replays (they could send or change things): "
                        + ", ".join(dry) + ". The agent is told they succeeded.")
    if not any(c.get("reason") or c.get("comment") for c in cases if c["source"] == "rating" and c["kind"] == "fix") \
            and any(c["source"] == "rating" and c["kind"] == "fix" for c in cases):
        warnings.append("Thumbs-down runs have no reason given, so what was wrong is inferred. "
                        "Adding a reason when rating makes the result better.")
    return {
        "can_start": not blockers, "blockers": blockers, "warnings": warnings,
        "cases": {"fix": n_fix, "keep": n_keep,
                  "from_eval": sum(1 for c in cases if c["source"] == "eval"),
                  "from_ratings": sum(1 for c in cases if c["source"] == "rating"),
                  "items": [{"id": c["id"], "kind": c["kind"], "source": c["source"], "task": c["task"][:200]}
                            for c in cases]},
        "credits": credits, "balance": balance,
        "models": {"agent": m["agent_model"], "judge": m["judge_model"], "optimizer": m["optimizer_model"]},
        "dry_run_tools": dry, "daily_limit": runner.DAILY_LIMIT, "used_today": today,
    }


async def start(db: AsyncSession, agent: Agent, user: User) -> AgentOptimization:
    from sqlalchemy import text
    # Serialize starts per agent: the active check + insert must be atomic.
    if db.bind.dialect.name == "postgresql":
        await db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"optimize:{agent.id}"})
    info = await preview(db, agent, user)
    if info["blockers"]:
        b = info["blockers"][0]
        raise OptimizeConflict(b["code"], b["message"])
    opt = AgentOptimization(agent_id=agent.id, user_id=user.id, base_version=agent.version,
                            base_prompt=agent.system_prompt, status=OptimizationStatus.QUEUED, phase="queued")
    db.add(opt)
    await db.commit()
    await db.refresh(opt)
    return opt


async def apply(db: AsyncSession, opt: AgentOptimization, agent: Agent, candidate: int,
                prompt: str | None = None, actor_id: str | None = None) -> Agent:
    """Set the candidate's prompt (optionally edited by the user) as a new
    agent version; the old one stays in version history (restorable)."""
    if opt.status != OptimizationStatus.READY:
        raise OptimizeConflict("NOT_READY", "This optimization has no results to apply.")
    await agent_history.lock(db, agent)
    if agent.version != opt.base_version:
        raise OptimizeConflict("AGENT_CHANGED", (
            "The agent was edited after this optimization started — its results no longer apply. Run a new one."))
    if agent.prompt_template_id:
        raise OptimizeConflict("PROMPT_TEMPLATE", "The agent now uses a Prompt Library prompt.")
    cands = opt.candidates or []
    if not 0 <= candidate < len(cands) or cands[candidate].get("rejected"):
        raise OptimizeConflict("NO_CANDIDATE", "That revision doesn't exist or was rejected.")
    new_prompt = (prompt if prompt is not None else cands[candidate]["prompt"]).strip()
    if not new_prompt:
        raise OptimizeConflict("EMPTY_PROMPT", "The prompt can't be empty.")
    await agent_history.keep_current(db, agent)
    agent.system_prompt = new_prompt
    opt.status = OptimizationStatus.APPLIED
    opt.applied_version, opt.applied_candidate = agent.version, candidate
    from app.utils.activity import record_activity
    await record_activity(db, org_id=agent.org_id, actor_id=actor_id or opt.user_id, event_type="agent.optimized",
                          target_type="agent", target_id=agent.id, target_name=agent.name,
                          summary=f"applied an Auto-Optimize revision to {agent.name} as version {agent.version}",
                          metadata={"version": agent.version, "optimization_id": opt.id})
    await db.commit()
    await db.refresh(agent)
    return agent


async def discard(db: AsyncSession, opt: AgentOptimization) -> None:
    """Dismiss results — or stop a pass that is still running (the runner
    checks between phases; credits for work already done are kept)."""
    if opt.status in (OptimizationStatus.APPLIED, OptimizationStatus.DISCARDED):
        return
    was_active = opt.status in OptimizationStatus.ACTIVE
    opt.status = OptimizationStatus.DISCARDED
    if not was_active:
        opt.completed_at = opt.completed_at or datetime.now(timezone.utc)
    await db.commit()
