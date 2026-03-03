from datetime import datetime

from pydantic import BaseModel


class NotificationOut(BaseModel):
    id: str
    agent_id: str | None
    run_id: str | None
    event: str
    title: str
    body: str
    is_read: bool
    created_at: datetime

    model_config = {"from_attributes": True}
