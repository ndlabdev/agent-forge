from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.agent import Agent
from app.models.notification_setting import NotificationSetting
from app.models.user import User
from app.schemas.notification_setting import NotificationSettingOut, NotificationSettingUpdate
from app.schemas.responses import NotificationSettingResponse

router = APIRouter()


async def _get_owned_agent(agent_id: str, user_id: str, db: AsyncSession) -> Agent:
    result = await db.execute(
        select(Agent).where(
            and_(Agent.id == agent_id, Agent.user_id == user_id, Agent.is_active == True)  # noqa: E712
        )
    )
    agent = result.scalar_one_or_none()
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AGENT_NOT_FOUND", "message": "Agent not found"},
        )
    return agent


@router.get(
    "/{agent_id}/notification-settings",
    summary="Get notification settings for an agent",
    response_model=NotificationSettingResponse,
)
async def get_notification_settings(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _get_owned_agent(agent_id, current_user.id, db)

    result = await db.execute(
        select(NotificationSetting).where(
            and_(
                NotificationSetting.agent_id == agent_id,
                NotificationSetting.user_id == current_user.id,
            )
        )
    )
    setting = result.scalar_one_or_none()

    # Return default settings if none exist yet
    if not setting:
        setting = NotificationSetting(
            agent_id=agent_id,
            user_id=current_user.id,
        )
        db.add(setting)
        await db.commit()
        await db.refresh(setting)

    return {
        "status": "success",
        "data": NotificationSettingOut.model_validate(setting).model_dump(),
    }


@router.put(
    "/{agent_id}/notification-settings",
    summary="Update notification settings for an agent",
    response_model=NotificationSettingResponse,
)
async def update_notification_settings(
    agent_id: str,
    body: NotificationSettingUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _get_owned_agent(agent_id, current_user.id, db)

    result = await db.execute(
        select(NotificationSetting).where(
            and_(
                NotificationSetting.agent_id == agent_id,
                NotificationSetting.user_id == current_user.id,
            )
        )
    )
    setting = result.scalar_one_or_none()

    if not setting:
        setting = NotificationSetting(
            agent_id=agent_id,
            user_id=current_user.id,
        )
        db.add(setting)

    for field, value in body.model_dump().items():
        setattr(setting, field, value)

    await db.commit()
    await db.refresh(setting)

    return {
        "status": "success",
        "data": NotificationSettingOut.model_validate(setting).model_dump(),
    }
