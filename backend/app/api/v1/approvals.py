import logging
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.redis_client import get_redis
from app.models.approval_request import ApprovalRequest, ApprovalStatus
from app.models.user import User
from app.schemas.approval import ApprovalDecision, ApprovalRequestOut
from app.schemas.responses import ApprovalRequestResponse, ApprovalRequestListResponse

logger = logging.getLogger(__name__)
router = APIRouter()

_VALID_STATUS_FILTERS = {"pending", "approved", "rejected", "expired", "all"}


@router.get("", summary="List approval requests", response_model=ApprovalRequestListResponse)
async def list_approvals(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    status_filter: Literal["pending", "approved", "rejected", "expired", "all"] = "pending",
) -> dict:
    query = select(ApprovalRequest).where(ApprovalRequest.user_id == current_user.id)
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
    approval.status = new_status
    approval.decided_by = current_user.id
    approval.decided_at = datetime.now(timezone.utc)
    await db.commit()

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
