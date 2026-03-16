from datetime import datetime
from typing import Any

from pydantic import BaseModel


class ToolOut(BaseModel):
    """Public tool info for agent creation UI."""

    name: str
    display_name: str
    description: str
    input_schema: dict[str, Any]
    category: str
    is_custom: bool = False

    model_config = {"from_attributes": True}
