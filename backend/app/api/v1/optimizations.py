"""Auto-Optimize API (app/core/optimize): preview, start, follow, apply, discard."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_single_step_agent, require_scope
from app.core.database import get_db
from app.core.optimize import service
from app.models.agent_optimization import AgentOptimization
from app.models.user import User

router = APIRouter()


class OptimizationApply(BaseModel):
    candidate: int = Field(ge=0, le=9)
    # The user's edit of the candidate prompt, if any.
    prompt: str | None = Field(default=None, min_length=1, max_length=50_000)


def _conflict(exc: service.OptimizeConflict) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail={"code": exc.code, "message": exc.message})


def _out(opt: AgentOptimization, detail: bool = True) -> dict:
    data = {
        "id": opt.id, "agent_id": opt.agent_id, "status": opt.status, "phase": opt.phase,
        "progress": opt.progress, "summary": opt.summary, "error_message": opt.error_message,
        "recommended": opt.recommended, "base_version": opt.base_version,
        "applied_version": opt.applied_version, "applied_candidate": opt.applied_candidate,
        "credits_used": opt.credits_used, "credits_reserved": opt.credits_reserved,
        "models": {"agent": opt.agent_model, "judge": opt.judge_model, "optimizer": opt.optimizer_model},
        "created_at": opt.created_at, "started_at": opt.started_at, "completed_at": opt.completed_at,
        "candidates_count": len(opt.candidates or []),
    }
    if detail:
        data.update(
            base_prompt=opt.base_prompt, diagnosis=opt.diagnosis,
            cases=[{k: c.get(k) for k in ("id", "kind", "source", "task", "reference", "reason", "comment",
                                          "assertions", "suite", "run_id")} for c in opt.cases or []],
            baseline=opt.baseline, candidates=opt.candidates,
        )
    return data


async def _owned(db: AsyncSession, agent_id: str, opt_id: str, user: User) -> AgentOptimization:
    """One of your optimizations — while you still manage its agent: it holds
    the agent's prompt (someone who left, or no longer manages it, doesn't read it)."""
    await get_single_step_agent(agent_id, user.id, db, user=user)
    opt = (
        await db.execute(
            select(AgentOptimization).where(
                AgentOptimization.id == opt_id, AgentOptimization.agent_id == agent_id,
                AgentOptimization.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if not opt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail={"code": "OPTIMIZATION_NOT_FOUND", "message": "Optimization not found"})
    return opt


@router.get("/{agent_id}/optimize/preview", summary="What an optimization would learn from, and its cost")
async def preview_optimization(
    agent_id: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await get_single_step_agent(agent_id, current_user.id, db, user=current_user)
    return {"status": "success", "data": await service.preview(db, agent, current_user)}


@router.post("/{agent_id}/optimizations", status_code=status.HTTP_201_CREATED, summary="Start an optimization")
async def start_optimization(
    agent_id: str,
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await get_single_step_agent(agent_id, current_user.id, db, user=current_user)
    try:
        opt = await service.start(db, agent, current_user)
    except service.OptimizeConflict as exc:
        raise _conflict(exc) from exc
    from app.workers.tasks import optimize_agent_task
    await asyncio.to_thread(optimize_agent_task.delay, opt.id)
    return {"status": "success", "data": _out(opt)}


@router.get("/{agent_id}/optimizations", summary="Optimizations of an agent, newest first")
async def list_optimizations(
    agent_id: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> dict:
    await get_single_step_agent(agent_id, current_user.id, db, user=current_user)
    rows = (
        await db.execute(
            select(AgentOptimization).where(
                AgentOptimization.agent_id == agent_id, AgentOptimization.user_id == current_user.id,
            ).order_by(AgentOptimization.created_at.desc()).limit(20)
        )
    ).scalars().all()
    return {"status": "success", "data": [_out(o, detail=False) for o in rows]}


@router.get("/{agent_id}/optimizations/{opt_id}", summary="Optimization detail")
async def get_optimization(
    agent_id: str, opt_id: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> dict:
    return {"status": "success", "data": _out(await _owned(db, agent_id, opt_id, current_user))}


@router.post("/{agent_id}/optimizations/{opt_id}/apply", summary="Apply a revision as a new agent version")
async def apply_optimization(
    agent_id: str, opt_id: str, body: OptimizationApply,
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await get_single_step_agent(agent_id, current_user.id, db, user=current_user)
    opt = await _owned(db, agent_id, opt_id, current_user)
    try:
        agent = await service.apply(db, opt, agent, body.candidate, body.prompt, actor_id=current_user.id)
    except service.OptimizeConflict as exc:
        raise _conflict(exc) from exc
    return {"status": "success", "data": {**_out(opt, detail=False), "agent_version": agent.version}}


@router.post("/{agent_id}/optimizations/{opt_id}/discard", summary="Dismiss results or stop a running optimization")
async def discard_optimization(
    agent_id: str, opt_id: str,
    current_user: User = Depends(require_scope("agents:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    opt = await _owned(db, agent_id, opt_id, current_user)
    await service.discard(db, opt)
    return {"status": "success", "data": _out(opt, detail=False)}
