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
    is_mcp: bool = False
    mcp_server_name: str | None = None
    # A custom / MCP tool: "personal" (your agents can use it) or "org" (the
    # organization's agents can). None for a built-in tool: any agent.
    scope: str | None = None

    model_config = {"from_attributes": True}
