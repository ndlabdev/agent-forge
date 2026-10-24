"""Runtime executor for MCP server tools: one call, one bounded connection."""

from __future__ import annotations

import logging
from typing import Any

import anyio

from app.tools.base import Tool, ToolResult
from app.tools.mcp.connection import McpConnectError, classify, connect
from app.tools.mcp.results import to_text

logger = logging.getLogger(__name__)

# A whole tool call — connecting included.
CALL_TIMEOUT = 60.0
# What a server's description may take of the model's context.
MAX_DESCRIPTION = 2_000
ERROR_PREFIX = "MCP tool error:"


class McpToolExecutor(Tool):
    """Proxies a tool call to an MCP server (tools/mcp)."""

    def __init__(self, *, call_name: str, server_name: str, tool_name: str, description: str | None,
                 input_schema: dict, url: str, transport: str, headers: dict[str, str],
                 server_id: str | None = None, oauth: bool = False, headers_error: str | None = None,
                 server_failing: bool = False) -> None:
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
        self._server_id = server_id
        self._oauth = oauth
        # Its headers couldn't be had (a secret missing, a sign-in needed): every call says why.
        self._headers_error = headers_error
        self._server_failing = server_failing

    @classmethod
    def from_db(cls, server: Any, tool_row: Any, headers: dict[str, str] | None,
                headers_error: str | None = None) -> McpToolExecutor:
        return cls(call_name=tool_row.call_name, server_name=server.name, tool_name=tool_row.name,
                   description=tool_row.description, input_schema=tool_row.input_schema,
                   url=server.url, transport=server.transport, headers=headers or {},
                   server_id=server.id, oauth=server.auth_type == "oauth", headers_error=headers_error,
                   server_failing=bool(server.last_error))

    async def _call(self, kwargs: dict[str, Any]) -> Any:
        try:
            with anyio.fail_after(CALL_TIMEOUT):
                async with connect(self._url, self._headers, transport=self._transport,
                                   read_timeout=CALL_TIMEOUT) as conn:
                    return await conn.client.call_tool(self._tool_name, kwargs)
        except (McpConnectError, TimeoutError):
            raise
        except BaseException as exc:  # noqa: BLE001 — SDK errors arrive in exception groups
            if isinstance(exc, anyio.get_cancelled_exc_class()):
                raise
            raise classify(exc) from None

    async def _run(self, **kwargs: Any) -> str:
        from app.tools.mcp import health
        if self._headers_error:
            return f"{ERROR_PREFIX} {self._headers_error}"
        try:
            try:
                result = await self._call(kwargs)
            except McpConnectError as exc:
                if exc.reason != "auth" or not self._oauth or not self._server_id:
                    raise
                # The token was refused before it expired (revoked, rotated): refreshed once.
                from app.tools.mcp import oauth
                self._headers = {**self._headers, "Authorization": await oauth.refresh(self._server_id, force=True)}
                result = await self._call(kwargs)
        except TimeoutError:
            message = f"{self._server_name} didn't answer within {int(CALL_TIMEOUT)} s"
        except McpConnectError as exc:
            logger.warning("mcp_tool_call_failed tool=%s reason=%s", self._tool_name, exc.reason)
            message = exc.message
        else:
            if self._server_id and self._server_failing:
                await health.record_call(self._server_id, None, had_error=True)
                self._server_failing = False
            return to_text(result)
        if self._server_id:
            await health.record_call(self._server_id, message, had_error=self._server_failing)
            self._server_failing = True
        return f"{ERROR_PREFIX} {message}"

    async def execute(self, **kwargs: Any) -> ToolResult:
        # A failure — the server's (is_error) or reaching it — is one for the
        # model and for the run's record (usage counts errors from it).
        result = await super().execute(**kwargs)
        if not result.is_error and result.content.startswith(ERROR_PREFIX):
            result.is_error = True
        return result

    def to_anthropic_schema(self) -> dict:
        return {"name": self.name, "description": self.description, "input_schema": self.input_schema}
