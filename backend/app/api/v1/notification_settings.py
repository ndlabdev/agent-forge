from fastapi import APIRouter, Depends
from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_owned_agent
from app.core.agent_access import Access
from app.core.database import get_db
from app.models.notification_setting import NotificationSetting
from app.models.user import User
from app.schemas.notification_setting import NotificationSettingOut, NotificationSettingUpdate
from app.schemas.responses import NotificationSettingResponse

router = APIRouter()


async def _settings_for(db: AsyncSession, agent_id: str, user_id: str) -> NotificationSetting:
    """Your settings for the agent, made with the defaults the first time.
    Two first requests at once: the second reads what the first made."""
    query = select(NotificationSetting).where(
        and_(NotificationSetting.agent_id == agent_id, NotificationSetting.user_id == user_id))
    setting = (await db.execute(query)).scalar_one_or_none()
    if setting is not None:
        return setting
    db.add(NotificationSetting(agent_id=agent_id, user_id=user_id))
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
    return (await db.execute(query)).scalar_one()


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

    setting = await _settings_for(db, agent_id, current_user.id)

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

    setting = await _settings_for(db, agent_id, current_user.id)

    for field, value in body.model_dump(exclude_none=True).items():
        setattr(setting, field, value)

    await db.commit()
    await db.refresh(setting)

    return {
        "status": "success",
        "data": NotificationSettingOut.model_validate(setting).model_dump(),
    }
