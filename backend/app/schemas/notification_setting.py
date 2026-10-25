from datetime import datetime

from pydantic import BaseModel


class NotificationSettingUpdate(BaseModel):
    """Only the fields sent change — one toggle at a time can't undo another."""
    on_success: bool | None = None
    on_failure: bool | None = None
    on_timeout: bool | None = None
    channel_in_app: bool | None = None
    channel_email: bool | None = None
    channel_push: bool | None = None


class NotificationSettingOut(BaseModel):
    id: str
    agent_id: str
    on_success: bool
    on_failure: bool
    on_timeout: bool
    channel_in_app: bool
    channel_email: bool
    channel_push: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
