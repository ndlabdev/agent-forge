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
    mcp_server_id: str | None = None
    # Its server was connected from the Apps page: the app (tools/mcp/directory.yaml key).
    mcp_app_key: str | None = None
    # An MCP tool: its name on the server, and whether the server's last check failed.
    mcp_tool_name: str | None = None
    mcp_server_error: bool = False
    # A custom / MCP tool: "personal" (your agents can use it) or "org" (the
    # organization's agents can). None for a built-in tool: any agent.
    scope: str | None = None
    # It changes or sends something outside the app (MCP tools: always).
    acts_outside: bool = False
    # An MCP tool: read_only | writes | destructive, as its server describes it;
    # and whether adding it to an agent makes the agent ask before running it.
    mcp_risk: str | None = None
    # A custom / MCP tool: read_only | writes | destructive (its method, its server's word).
    risk: str | None = None
    asks_before: bool | None = None

    model_config = {"from_attributes": True}
