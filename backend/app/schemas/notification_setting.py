from datetime import datetime

from pydantic import BaseModel


class NotificationSettingUpdate(BaseModel):
    on_success: bool = True
    on_failure: bool = True
    on_timeout: bool = True
    channel_in_app: bool = True
    channel_email: bool = False
    channel_push: bool = False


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
