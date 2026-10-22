"""Runtime executor for MCP server tools: one call, one bounded connection."""

from __future__ import annotations

import logging
from typing import Any

import anyio

from app.tools.base import Tool
from app.tools.mcp.connection import McpConnectError, classify, connect
from app.tools.mcp.results import to_text

logger = logging.getLogger(__name__)

# A whole tool call — connecting included.
CALL_TIMEOUT = 60.0
# What a server's description may take of the model's context.
MAX_DESCRIPTION = 2_000


class McpToolExecutor(Tool):
    """Proxies a tool call to an MCP server (tools/mcp)."""

    def __init__(self, *, call_name: str, server_name: str, tool_name: str, description: str | None,
                 input_schema: dict, url: str, transport: str, headers: dict[str, str]) -> None:
        self.name = call_name
        # The model is told where a tool comes from; a long description is cut.
        text = (description or f"Tool '{tool_name}'").strip()[:MAX_DESCRIPTION]
        self.description = f"[MCP server: {server_name}] {text}"
        self.input_schema = input_schema or {"type": "object", "properties": {}}
        self._tool_name = tool_name
        self._server_name = server_name
        self._url = url
        self._transport = transport
        self._headers = headers

    @classmethod
    def from_db(cls, server: Any, tool_row: Any, headers: dict[str, str]) -> McpToolExecutor:
        return cls(call_name=tool_row.call_name, server_name=server.name, tool_name=tool_row.name,
                   description=tool_row.description, input_schema=tool_row.input_schema,
                   url=server.url, transport=server.transport, headers=headers)

    async def _run(self, **kwargs: Any) -> str:
        try:
            with anyio.fail_after(CALL_TIMEOUT):
                async with connect(self._url, self._headers, transport=self._transport,
                                   read_timeout=CALL_TIMEOUT) as conn:
                    result = await conn.client.call_tool(self._tool_name, kwargs)
            return to_text(result)
        except TimeoutError:
            return f"MCP tool error: {self._server_name} didn't answer within {int(CALL_TIMEOUT)} s"
        except McpConnectError as exc:
            logger.warning("mcp_tool_call_failed tool=%s reason=%s", self._tool_name, exc.reason)
            return f"MCP tool error: {exc.message}"
        except BaseException as exc:  # noqa: BLE001 — SDK errors arrive in exception groups
            if isinstance(exc, anyio.get_cancelled_exc_class()):
                raise
            err = classify(exc)
            logger.warning("mcp_tool_call_failed tool=%s reason=%s", self._tool_name, err.reason)
            return f"MCP tool error: {err.message}"

    def to_anthropic_schema(self) -> dict:
        return {"name": self.name, "description": self.description, "input_schema": self.input_schema}
