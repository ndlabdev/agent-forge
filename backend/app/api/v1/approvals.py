import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, select, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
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


@router.get("", summary="List approval requests", response_model=ApprovalRequestListResponse)
async def list_approvals(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    status_filter: Literal["pending", "approved", "rejected", "expired", "all"] = "pending",
    run_id: str | None = Query(default=None, max_length=64),
    workflow_run_id: str | None = Query(default=None, max_length=64),
) -> dict:
    query = select(ApprovalRequest).where(ApprovalRequest.user_id == current_user.id)
    if run_id:
        query = query.where(ApprovalRequest.run_id == run_id)
    if workflow_run_id:
        query = query.where(ApprovalRequest.workflow_run_id == workflow_run_id)
    if status_filter != "all":
        query = query.where(ApprovalRequest.status == status_filter)
    query = query.order_by(ApprovalRequest.created_at.desc()).limit(50)

    result = await db.execute(query)
    approvals = result.scalars().all()

    return {
        "status": "success",
        "data": [ApprovalRequestOut.model_validate(a).model_dump() for a in approvals],
    }


@router.get("/count", summary="Count pending approvals")
async def count_pending_approvals(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(func.count()).select_from(ApprovalRequest).where(
            and_(
                ApprovalRequest.user_id == current_user.id,
                ApprovalRequest.status == ApprovalStatus.PENDING,
            )
        )
    )
    return {"status": "success", "data": {"count": result.scalar() or 0}}


@router.get("/{approval_id}", summary="Get one approval with context", response_model=ApprovalDetailResponse)
async def get_approval(
    approval_id: str,
    current_user: User = Depends(get_current_user),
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
                ApprovalRequest.user_id == current_user.id,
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
        **ApprovalRequestOut.model_validate(approval).model_dump(),
        agent_name=agent_name,
        run_task=(run_task or "")[:2000] or None,
        run_status=run_status,
        expires_at=approval.created_at + timedelta(seconds=approval.timeout_seconds or 0),
    )
    return {"status": "success", "data": detail.model_dump()}


@router.post("/{approval_id}/decide", summary="Approve or reject", response_model=ApprovalRequestResponse)
async def decide_approval(
    approval_id: str,
    body: ApprovalDecision,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(ApprovalRequest).where(
            and_(
                ApprovalRequest.id == approval_id,
                ApprovalRequest.user_id == current_user.id,
            )
        )
    )
    approval = result.scalar_one_or_none()
    if not approval:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "APPROVAL_NOT_FOUND", "message": "Approval request not found"},
        )

    if approval.status != ApprovalStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "ALREADY_DECIDED", "message": "Request has already been decided"},
        )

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
        )
        .returning(ApprovalRequest.id)
    )
    if decided.fetchone() is None:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "ALREADY_DECIDED", "message": "Request has already been decided"},
        )
    run_status = (
        await db.execute(select(Run.status).where(Run.id == approval.run_id))
    ).scalar_one_or_none()
    await db.commit()
    await db.refresh(approval)

    if approval.workflow_run_id:
        # An approval step of a workflow run: the run continues from its
        # checkpoint. A lost enqueue is picked up by the paused-run sweeper.
        try:
            from app.workers.tasks import run_workflow_task
            await asyncio.to_thread(run_workflow_task.delay, approval.workflow_run_id)
        except Exception:
            logger.warning("resume_enqueue_failed workflow_run=%s", approval.workflow_run_id, exc_info=True)
    elif run_status == RunStatus.WAITING_APPROVAL:
        # The run is paused (no worker attached) — schedule its resumption.
        # If the broker is unreachable the paused-run sweeper picks it up
        # within a minute, so the decision itself is never lost.
        try:
            from app.workers.tasks import resume_agent_run_task
            await asyncio.to_thread(resume_agent_run_task.delay, approval.run_id)
        except Exception:
            logger.warning("resume_enqueue_failed run=%s", approval.run_id, exc_info=True)
    else:
        # A run waiting inline (nested run that can't suspend) listens here.
        redis = await get_redis()
        await redis.publish(
            f"approval:{approval.run_id}:{approval.id}",
            new_status,
        )

    logger.info(
        "approval_decided user=%s approval=%s run=%s tool=%s action=%s",
        current_user.id, approval_id, approval.run_id or approval.workflow_run_id, approval.tool_name, body.action,
    )

    return {
        "status": "success",
        "data": ApprovalRequestOut.model_validate(approval).model_dump(),
    }
