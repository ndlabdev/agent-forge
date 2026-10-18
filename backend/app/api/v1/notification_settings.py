from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_owned_agent
from app.core.agent_access import Access
from app.core.database import get_db
from app.models.notification_setting import NotificationSetting
from app.models.user import User
from app.schemas.notification_setting import NotificationSettingOut, NotificationSettingUpdate
from app.schemas.responses import NotificationSettingResponse

router = APIRouter()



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
    await get_owned_agent(agent_id, current_user.id, db, need=Access.USE)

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
    await get_owned_agent(agent_id, current_user.id, db, need=Access.USE)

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

    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(setting, field, value)

    await db.commit()
    await db.refresh(setting)

    return {
        "status": "success",
        "data": NotificationSettingOut.model_validate(setting).model_dump(),
    }
