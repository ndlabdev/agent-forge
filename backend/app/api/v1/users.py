import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.llm_router import TIER_CONCURRENT_LIMITS
from app.core.rate_limit import change_password_rate_limit
from app.core.redis_client import revoke_refresh_token
from app.models.agent import Agent
from app.models.agent_schedule import AgentSchedule
from app.models.notification import Notification
from app.models.notification_setting import NotificationSetting
from app.models.run import Run
from app.models.user import User
from app.models.user_api_key import UserApiKey
from app.models.workflow import Workflow
from app.models.workflow_run import WorkflowRun
from app.schemas.responses import MessageResponse, QuotasResponse, UserResponse
from app.schemas.user import ChangePasswordRequest, DeleteAccountRequest, UserOut, UserUpdate
from app.utils.security import hash_password, verify_password

router = APIRouter()


@router.get("/me", summary="Get current user profile", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)) -> dict:
    return {
        "status": "success",
        "data": UserOut.model_validate(current_user).model_dump(),
    }


@router.patch("/me", summary="Update current user profile", response_model=UserResponse)
async def update_profile(
    body: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if body.name is not None:
        current_user.name = body.name

    await db.commit()
    await db.refresh(current_user)

    return {
        "status": "success",
        "data": UserOut.model_validate(current_user).model_dump(),
    }


@router.post("/me/change-password", summary="Change account password", response_model=MessageResponse)
async def change_password(
    body: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(change_password_rate_limit),
) -> dict:
    if not current_user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "SOCIAL_LOGIN", "message": "This account uses social login. Password change is not available."},
        )

    if not verify_password(body.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_PASSWORD", "message": "Current password is incorrect"},
        )

    current_user.password_hash = hash_password(body.new_password)
    await db.commit()

    # Invalidate existing sessions
    await revoke_refresh_token(str(current_user.id))
    logger.info("password_changed user=%s", current_user.id)

    return {"status": "success", "message": "Password updated"}


@router.get("/me/quotas", summary="Get current usage quotas and limits", response_model=QuotasResponse)
async def get_quotas(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    concurrent_limit = TIER_CONCURRENT_LIMITS.get(current_user.tier, 3)

    active_runs = (await db.execute(
        select(func.count()).select_from(Run).where(
            and_(Run.user_id == current_user.id, Run.status.in_(["pending", "running"]))
        )
    )).scalar() or 0

    total_agents = (await db.execute(
        select(func.count()).select_from(Agent).where(
            and_(Agent.user_id == current_user.id, Agent.is_active.is_(True))
        )
    )).scalar() or 0

    total_schedules = (await db.execute(
        select(func.count()).select_from(AgentSchedule).where(
            AgentSchedule.user_id == current_user.id
        )
    )).scalar() or 0

    # Monthly credits by plan
    monthly_credits = {"free": 0, "pro": 600, "business": 1800}

    return {
        "status": "success",
        "data": {
            "tier": current_user.tier,
            "credits": {
                "current": current_user.credits,
                "monthly_allowance": monthly_credits.get(current_user.tier, 0),
            },
            "concurrent_runs": {
                "current": active_runs,
                "limit": concurrent_limit,
            },
            "agents": {
                "current": total_agents,
            },
            "schedules": {
                "current": total_schedules,
                "limit_per_agent": 5,
            },
        },
    }


@router.post("/me/revoke-sessions", summary="Revoke all active sessions", response_model=MessageResponse)
async def revoke_all_sessions(
    current_user: User = Depends(get_current_user),
) -> dict:
    await revoke_refresh_token(str(current_user.id))
    logger.info("sessions_revoked user=%s", current_user.id)
    return {"status": "success", "message": "All sessions have been revoked. Please log in again."}


@router.delete("/me", summary="Permanently delete account", response_model=MessageResponse)
async def delete_account(
    body: DeleteAccountRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Verify password for password-based accounts
    if current_user.password_hash:
        if not body.password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "PASSWORD_REQUIRED", "message": "Password is required to delete account"},
            )
        if not verify_password(body.password, current_user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INVALID_PASSWORD", "message": "Password is incorrect"},
            )

    user_id = str(current_user.id)

    # Delete data without CASCADE (runs, workflows, workflow_runs, notifications)
    await db.execute(delete(WorkflowRun).where(WorkflowRun.user_id == user_id))
    await db.execute(delete(Workflow).where(Workflow.user_id == user_id))
    await db.execute(delete(Run).where(Run.user_id == user_id))
    await db.execute(delete(Notification).where(Notification.user_id == user_id))
    await db.execute(delete(NotificationSetting).where(NotificationSetting.user_id == user_id))

    # Delete user (CASCADE handles: agents, schedules, api_keys, credit_transactions, etc.)
    await db.delete(current_user)
    await db.commit()

    # Revoke tokens
    await revoke_refresh_token(user_id)

    logger.info("account_deleted user=%s email=%s", user_id, current_user.email)
    return {"status": "success", "message": "Account permanently deleted"}
