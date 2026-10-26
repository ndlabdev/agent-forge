from datetime import datetime

from pydantic import BaseModel, Field


class ActivityOut(BaseModel):
    id: str
    org_id: str | None
    actor_id: str
    actor_name: str | None = None
    actor_avatar: str | None = None
    event_type: str
    target_type: str
    target_id: str | None
    target_name: str | None
    agent_id: str | None = None
    summary: str
    metadata: dict | None = Field(None, validation_alias="metadata_")
    created_at: datetime

    model_config = {"from_attributes": True}
