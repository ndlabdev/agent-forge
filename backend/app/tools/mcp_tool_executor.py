"""Runtime executor for MCP server tools."""

from __future__ import annotations

import logging
from typing import Any

from app.core.providers.errors import sanitize_error
from app.tools.base import Tool
from app.tools.mcp_client import McpClient

logger = logging.getLogger(__name__)


class McpToolExecutor(Tool):
    """Proxies tool calls to an MCP server."""

    def __init__(
        self,
        *,
        tool_name: str,
        display_name: str,
        tool_description: str,
        tool_input_schema: dict,
        server_url: str,
        server_transport: str,
        auth_headers: dict[str, str],
        mcp_tool_name: str,
    ) -> None:
        self.name = tool_name
        self.description = tool_description
        self.input_schema = tool_input_schema
        self._display_name = display_name
        self._server_url = server_url
        self._server_transport = server_transport
        self._auth_headers = auth_headers
        self._mcp_tool_name = mcp_tool_name

    @classmethod
    def from_db(
        cls,
        server: Any,
        tool_row: Any,
        auth_headers: dict[str, str],
    ) -> McpToolExecutor:
        """Create executor from DB model rows (McpServer + McpServerTool)."""
        return cls(
            tool_name=f"mcp_{server.name}_{tool_row.name}",
            display_name=f"{tool_row.name} ({server.name})",
            tool_description=tool_row.description or f"MCP tool '{tool_row.name}' from {server.name}",
            tool_input_schema=tool_row.input_schema or {"type": "object", "properties": {}},
            server_url=server.url,
            server_transport=server.transport,
            auth_headers=auth_headers,
            mcp_tool_name=tool_row.name,
        )

    async def _run(self, **kwargs: Any) -> str:
        try:
            async with McpClient(
                url=self._server_url,
                transport=self._server_transport,
                auth_headers=self._auth_headers,
            ) as client:
                await client.initialize()
                return await client.call_tool(self._mcp_tool_name, kwargs)
        except Exception as exc:
            logger.warning("mcp_tool_call_failed tool=%s server=%s: %s", self._mcp_tool_name, self._server_url, exc)
            return f"MCP tool error: {sanitize_error(exc, is_byok=False)}"

    def to_anthropic_schema(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }
