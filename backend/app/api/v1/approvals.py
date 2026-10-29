import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, or_, select, true, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_scope
from app.core import key_scope
from app.core.agent_access import Access, accessible_agents
from app.core.database import get_db
from app.core.redis_client import get_redis
from app.models.agent import Agent
from app.models.approval_request import ApprovalRequest, ApprovalStatus
from app.models.run import Run, RunStatus
from app.models.user import User
from app.schemas.approval import ApprovalDecision, ApprovalDetailOut, ApprovalRequestOut
from app.schemas.responses import (
    ApprovalDetailResponse,
    ApprovalRequestListResponse,
    ApprovalRequestResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter()

_VALID_STATUS_FILTERS = {"pending", "approved", "rejected", "expired", "all"}


def _managed(user_id: str):
    """Agents the person manages (core/agent_access)."""
    return select(Agent.id).where(Agent.is_active.is_(True), accessible_agents(user_id, Access.MANAGE))


def _in_key_scope():
    """Requests of agents the request's API key reaches (any, signed in)."""
    if key_scope.current() is None:
        return true()
    return ApprovalRequest.agent_id.in_(select(Agent.id).where(key_scope.agents_sql()))


def _decidable(user_id: str):
    """Requests the person decides: those of their own runs — unless the run's
    agent is managed by others (for_managers) — and those for_managers on an
    agent they manage (docs/ORG_PLAN.md F7)."""
    return and_(_in_key_scope(), or_(
        and_(ApprovalRequest.user_id == user_id, ApprovalRequest.for_managers.is_(False)),
        and_(ApprovalRequest.for_managers.is_(True), ApprovalRequest.agent_id.in_(_managed(user_id))),
    ))


def _visible(user_id: str):
    """What the person sees: what they decide, and their own runs' requests
    waiting for the agent's managers."""
    return and_(_in_key_scope(), or_(ApprovalRequest.user_id == user_id, _decidable(user_id)))


async def _out(db: AsyncSession, user_id: str, approvals: list[ApprovalRequest]) -> list[dict]:
    """With whether the person may decide each (one query for the managed ones)."""
    waiting = {a.agent_id for a in approvals if a.for_managers}
    managed = set()
    if waiting:
        managed = set((await db.execute(_managed(user_id).where(Agent.id.in_(waiting)))).scalars().all())
    others = {a.user_id for a in approvals if a.user_id != user_id}
    names: dict[str, str | None] = {}
    if others:
        names = dict((await db.execute(select(User.id, User.name).where(User.id.in_(others)))).all())
    agent_ids = {a.agent_id for a in approvals}
    agent_names: dict[str, str] = {}
    if agent_ids:
        agent_names = dict((await db.execute(select(Agent.id, Agent.name).where(Agent.id.in_(agent_ids)))).all())
    out = []
    for a in approvals:
        data = ApprovalRequestOut.model_validate(a).model_dump()
        data["can_decide"] = (a.agent_id in managed) if a.for_managers else a.user_id == user_id
        data["is_yours"] = a.user_id == user_id
        data["requested_by"] = None if data["is_yours"] else (names.get(a.user_id) or "a member")
        data["agent_name"] = agent_names.get(a.agent_id)
        out.append(data)
    return out


@router.get("", summary="List approval requests", response_model=ApprovalRequestListResponse)
async def list_approvals(
    current_user: User = Depends(require_scope("approvals:read")),
    db: AsyncSession = Depends(get_db),
    status_filter: Literal["pending", "approved", "rejected", "expired", "all"] = "pending",
    run_id: str | None = Query(default=None, max_length=64),
) -> dict:
    query = select(ApprovalRequest).where(_visible(current_user.id))
    if run_id:
        # The run's own and those of the runs it started (a step of a
        # multi-step agent, a helper agent): they wait inline, and the chat or
        # page following the run is where someone is to answer them.
        tree = select(Run.id).where(or_(Run.id == run_id, Run.root_run_id == run_id))
        query = query.where(ApprovalRequest.run_id.in_(tree))
    if status_filter != "all":
        query = query.where(ApprovalRequest.status == status_filter)
    query = query.order_by(ApprovalRequest.created_at.desc()).limit(50)

    result = await db.execute(query)
    approvals = result.scalars().all()

    return {"status": "success", "data": await _out(db, current_user.id, list(approvals))}


@router.get("/count", summary="Count pending approvals")
async def count_pending_approvals(
    current_user: User = Depends(require_scope("approvals:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        # Waiting for you: what you decide.
        select(func.count()).select_from(ApprovalRequest).where(
            and_(
                _decidable(current_user.id),
                ApprovalRequest.status == ApprovalStatus.PENDING,
            )
        )
    )
    return {"status": "success", "data": {"count": result.scalar() or 0}}


@router.get("/{approval_id}", summary="Get one approval with context", response_model=ApprovalDetailResponse)
async def get_approval(
    approval_id: str,
    current_user: User = Depends(require_scope("approvals:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Approval + the agent / run context needed to decide it. Backs the
    review page a push notification opens."""
    row = (
        await db.execute(
            select(ApprovalRequest, Agent.name, Run.task, Run.status)
            .outerjoin(Agent, Agent.id == ApprovalRequest.agent_id)
            .outerjoin(Run, Run.id == ApprovalRequest.run_id)
            .where(
                ApprovalRequest.id == approval_id,
                _visible(current_user.id),
            )
        )
    ).one_or_none()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "APPROVAL_NOT_FOUND", "message": "Approval request not found"},
        )
    approval, agent_name, run_task, run_status = row
    detail = ApprovalDetailOut(
        **{**(await _out(db, current_user.id, [approval]))[0], "agent_name": agent_name},
        run_task=(run_task or "")[:2000] or None,
        run_status=run_status,
        expires_at=approval.created_at + timedelta(seconds=approval.timeout_seconds or 0),
    )
    return {"status": "success", "data": detail.model_dump()}


async def _enqueue_resume(run_id: str) -> None:
    """The run is paused (no worker attached) — schedule its resumption. If
    the broker is unreachable the paused-run sweeper picks it up within a
    minute, so the decision itself is never lost."""
    try:
        from app.workers.tasks import resume_agent_run_task
        await asyncio.to_thread(resume_agent_run_task.delay, run_id)
    except Exception:
        logger.warning("resume_enqueue_failed run=%s", run_id, exc_info=True)


@router.post("/{approval_id}/decide", summary="Approve or reject", response_model=ApprovalRequestResponse)
async def decide_approval(
    approval_id: str,
    body: ApprovalDecision,
    current_user: User = Depends(require_scope("approvals:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(ApprovalRequest).where(
            and_(
                ApprovalRequest.id == approval_id,
                _visible(current_user.id),
            )
        )
    )
    approval = result.scalar_one_or_none()
    if not approval:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "APPROVAL_NOT_FOUND", "message": "Approval request not found"},
        )
    if not (await _out(db, current_user.id, [approval]))[0]["can_decide"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "MANAGERS_DECIDE",
            "message": "This waits for the agent's managers: you can use the agent, they decide its approvals"})

    if approval.status != ApprovalStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "ALREADY_DECIDED", "message": "Request has already been decided"},
        )

    run_status = (
        await db.execute(select(Run.status).where(Run.id == approval.run_id))
    ).scalar_one_or_none()
    deadline = approval.created_at + timedelta(seconds=approval.timeout_seconds or 0)
    if deadline.tzinfo is None:  # SQLite hands back naive timestamps
        deadline = deadline.replace(tzinfo=timezone.utc)
    if run_status is None or run_status in RunStatus.TERMINAL or datetime.now(timezone.utc) >= deadline:
        # Past its time, or its run is over: nothing waits for this answer any
        # more (an inline wait has stopped listening). Say so — not "resuming".
        await db.execute(update(ApprovalRequest).where(
            ApprovalRequest.id == approval.id, ApprovalRequest.status == ApprovalStatus.PENDING,
        ).values(status=ApprovalStatus.EXPIRED))
        await db.commit()
        if run_status == RunStatus.WAITING_APPROVAL:
            await _enqueue_resume(approval.run_id)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {
            "code": "APPROVAL_EXPIRED",
            "message": "This request has expired — the run no longer waits for it"})

    new_status = ApprovalStatus.APPROVED if body.action == "approve" else ApprovalStatus.REJECTED
    # Conditional on still-pending: of two concurrent decisions (double click,
    # two tabs) or a decision racing the expiry sweep, exactly one wins.
    decided = await db.execute(
        update(ApprovalRequest)
        .where(
            ApprovalRequest.id == approval.id,
            ApprovalRequest.status == ApprovalStatus.PENDING,
        )
        .values(
            status=new_status,
            decided_by=current_user.id,
            decided_at=datetime.now(timezone.utc),
            # What should change, when rejecting: the step that is redone is given it.
            comment=(body.comment or "").strip() or None if body.action == "reject" else None,
        )
        .returning(ApprovalRequest.id)
    )
    if decided.fetchone() is None:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "ALREADY_DECIDED", "message": "Request has already been decided"},
        )
    await db.commit()
    await db.refresh(approval)

    if run_status == RunStatus.WAITING_APPROVAL:
        await _enqueue_resume(approval.run_id)
    else:
        # A run waiting inline (nested run that can't suspend) listens here.
        redis = await get_redis()
        await redis.publish(
            f"approval:{approval.run_id}:{approval.id}",
            new_status,
        )

    logger.info(
        "approval_decided user=%s approval=%s run=%s tool=%s action=%s",
        current_user.id, approval_id, approval.run_id, approval.tool_name, body.action,
    )

    return {
        "status": "success",
        "data": ApprovalRequestOut.model_validate(approval).model_dump(),
    }
