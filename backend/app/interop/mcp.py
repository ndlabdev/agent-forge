"""MCP server: an agent is a tool (docs/features/agent-interop.md §2).

Dual-era on one Streamable HTTP endpoint:
- legacy (2025-03-26 … 2025-11-25, what most clients speak today):
  `initialize` → `notifications/initialized`, `ping`, `tools/list`, `tools/call`;
  no session is issued (optional in those revisions; this server keeps no state).
- modern (2026-07-28): no handshake; every request carries `_meta`
  protocolVersion / clientCapabilities and the `Mcp-Method` / `Mcp-Name`
  headers; `server/discover`; results carry `resultType`.

Agents that make artifacts link their tools to an MCP Apps view
(app/interop/mcp_app.py): hosts that support it show the charts and tables
in the conversation; others get them summarised in the text.

A tools/call waits up to MCP_SYNC_WAIT_SECONDS for the run (streaming
`notifications/progress` over SSE when the client asked for progress), then
returns the run_id for `get_run_result` — clients commonly give up at 60 s.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
from typing import Any, AsyncIterator

from fastapi import Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.pipeline import has_approval_step
from app.config import get_settings
from app.core.database import AsyncSessionFactory
from app.interop import common, mcp_app
from app.interop.common import AuthError, CallError, Caller

logger = logging.getLogger(__name__)

MODERN = "2026-07-28"
LEGACY = ("2025-11-25", "2025-06-18", "2025-03-26")
SERVER_INFO = {"name": "heedpilot", "title": "Heedpilot agents", "version": "1.0.0"}
INSTRUCTIONS = (
    "Each tool is an Heedpilot agent: send it a task in plain language and it answers, using its own tools "
    "and knowledge bases, with cited sources. Pass the conversation_id from an answer to continue that "
    "conversation. Long tasks may return a run_id instead of the answer: call get_run_result with it."
)
GET_RUN_RESULT = "get_run_result"

# Errors defined by the specification only (2026-07-28 basic/index#error-codes).
PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS = -32700, -32600, -32601, -32602
RESOURCE_NOT_FOUND = -32002
CAPABILITIES = {"tools": {"listChanged": False}, "resources": {"listChanged": False}}
HEADER_MISMATCH, UNSUPPORTED_VERSION = -32020, -32022

RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "run_id": {"type": "string"},
        "status": {"type": "string", "enum": ["completed", "failed", "cancelled", "running", "waiting_approval"]},
        # Absent rather than null: one `type` per property keeps the schema
        # portable to single-type dialects (e.g. Gemini function declarations).
        "answer": {"type": "string"},
        # The typed answer of an agent with an output schema (the agent's tool lists that schema).
        "output": {"type": "object"},
        "error": {"type": "string"},
        "sources": {"type": "array", "items": {"type": "object"}},
        "files": {"type": "array", "items": {"type": "object"}},
        "credits_used": {"type": "integer"},
        "conversation_id": {"type": "string"},
        "run_url": {"type": "string"},
        # Summary of the artifacts shown with the answer (content is in _meta, for the view).
        "artifacts": {"type": "array", "items": {"type": "object"}},
    },
    "required": ["run_id", "status"],
}


class _Era:
    def __init__(self, modern: bool, version: str) -> None:
        self.modern, self.version = modern, version

    @property
    def structured(self) -> bool:  # outputSchema / structuredContent: 2025-06-18+
        return self.modern or self.version >= "2025-06-18"


# ── JSON-RPC helpers ─────────────────────────────────────────


def _error(id_: Any, code: int, message: str, data: Any = None, status: int = 200, headers: dict | None = None) -> JSONResponse:
    err: dict = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    body: dict = {"jsonrpc": "2.0", "error": err}
    if id_ is not None:
        body["id"] = id_
    return JSONResponse(body, status_code=status, headers=headers)


def _result(era: _Era, result: dict) -> dict:
    if era.modern:
        result = {"resultType": "complete", **result}
        result.setdefault("_meta", {})["io.modelcontextprotocol/serverInfo"] = SERVER_INFO
    return result


def _ok(id_: Any, era: _Era, result: dict) -> JSONResponse:
    return JSONResponse({"jsonrpc": "2.0", "id": id_, "result": _result(era, result)})


def _decode_header(value: str | None) -> str | None:
    if value and value.startswith("=?base64?") and value.endswith("?="):
        try:
            return base64.b64decode(value[9:-2]).decode()
        except (ValueError, UnicodeDecodeError):
            return None
    return value


def _auth_response(exc: AuthError, id_: Any) -> JSONResponse:
    if exc.status == 403:
        challenge = f'Bearer error="insufficient_scope", scope="{exc.scope}", error_description="{exc.message}"'
    else:
        challenge = 'Bearer realm="agentforge", error="invalid_token"' if exc.code != "AUTH_REQUIRED" else 'Bearer realm="agentforge"'
    return _error(id_, INVALID_REQUEST, exc.message, {"code": exc.code}, status=exc.status,
                  headers={"WWW-Authenticate": challenge})


# ── tools ────────────────────────────────────────────────────


def _tool(name: str, agent: Any, depths: list[str], era: _Era) -> dict:
    interop = common.interop_of(agent)
    desc = (interop.get("tool_description") or agent.description or f"Ask the {agent.name} agent.").strip()
    desc += ("\n\nReturns the agent's answer with its cited sources. To continue the same conversation, pass "
             "the conversation_id from a previous answer.")
    props: dict = {
        "task": {"type": "string", "maxLength": common.MAX_TASK_CHARS,
                 "description": "What the agent should do or answer, in plain language. Include all the context it needs."},
        "conversation_id": {"type": "string", "description": "Continue an earlier conversation with this agent."},
    }
    if depths:
        props["deep_research"] = {
            "type": "string", "enum": depths,
            "description": ("Run a multi-source web research report instead of a quick answer (takes minutes; "
                            "you'll get a run_id to pass to get_run_result)."),
        }
    tool = {"name": name, "title": agent.name, "description": desc,
            "inputSchema": {"type": "object", "properties": props, "required": ["task"], "additionalProperties": False}}
    if era.structured:
        tool["outputSchema"] = RESULT_SCHEMA
        if getattr(agent, "output_schema", None):
            tool["outputSchema"] = {**RESULT_SCHEMA,
                                    "properties": {**RESULT_SCHEMA["properties"], "output": agent.output_schema}}
    if mcp_app.can_make_artifacts(agent):
        tool["_meta"] = mcp_app.tool_meta()
    return tool


def _get_run_result_tool(era: _Era, ui: bool) -> dict:
    tool = {
        "name": GET_RUN_RESULT, "title": "Get an agent run's result",
        "description": ("Get the answer of an agent run that was still working (waits up to ~45 s). "
                        "Call again while the status is 'running'."),
        "inputSchema": {"type": "object", "properties": {"run_id": {"type": "string"}},
                        "required": ["run_id"], "additionalProperties": False},
    }
    if era.structured:
        tool["outputSchema"] = RESULT_SCHEMA
    if ui:
        tool["_meta"] = mcp_app.tool_meta()
    return tool


async def _tools(db: AsyncSession, caller: Caller, agent_id: str | None, era: _Era) -> tuple[dict, list[dict]]:
    from app.core.research import allowed_depths
    named = common.tool_names(await common.exposed_agents(db, caller, "mcp", agent_id))
    depths = allowed_depths(caller.user.tier)
    # Deterministic order (clients cache the list; prompt caches stay warm): by name.
    tools = [_tool(n, named[n], depths, era) for n in sorted(named)]
    ui = any(mcp_app.can_make_artifacts(a) for a in named.values())
    return named, [*tools, _get_run_result_tool(era, ui)]


def _tool_result(era: _Era, result: dict | None = None, error: str | None = None,
                 artifacts: list[dict] | None = None) -> dict:
    if error is not None:
        return {"content": [{"type": "text", "text": error}], "isError": True}
    text = common.answer_text(result)
    if artifacts:
        text += "\n\n" + mcp_app.summary_text(artifacts, result["run_url"])
    out: dict = {"content": [{"type": "text", "text": text}], "isError": result["status"] == "failed"}
    if era.structured:
        out["structuredContent"] = {k: v for k, v in result.items() if v is not None}
        if artifacts:
            out["structuredContent"]["artifacts"] = mcp_app.summary(artifacts)
    if artifacts:
        out["_meta"] = {mcp_app.META_KEY: artifacts}
    return out


# ── entry point ──────────────────────────────────────────────


async def handle(request: Request, db: AsyncSession, agent_id: str | None = None) -> Response:
    if not common.origin_allowed(request):
        return _error(None, INVALID_REQUEST, "Origin not allowed", status=403)
    body_bytes = await request.body()
    if len(body_bytes) > get_settings().INTEROP_MAX_BODY_BYTES:
        return _error(None, INVALID_REQUEST, "Request body too large", status=413)
    try:
        msg = json.loads(body_bytes or b"null")
    except ValueError:
        return _error(None, PARSE_ERROR, "Parse error", status=400)
    if isinstance(msg, list):
        return _error(None, INVALID_REQUEST, "JSON-RPC batches are not supported", status=400)
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        return _error(msg.get("id") if isinstance(msg, dict) else None, INVALID_REQUEST, "Invalid request", status=400)

    id_ = msg.get("id")
    method: str = msg["method"]
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
    meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
    header_version = request.headers.get("mcp-protocol-version")
    is_notification = "id" not in msg

    # ── era and transport validation ──
    if "io.modelcontextprotocol/protocolVersion" in meta or header_version == MODERN:
        version = meta.get("io.modelcontextprotocol/protocolVersion")
        if not version or "io.modelcontextprotocol/clientCapabilities" not in meta:
            return _error(id_, INVALID_PARAMS, "Missing required _meta fields (protocolVersion, clientCapabilities)",
                          status=400)
        if version != MODERN:
            return _error(id_, UNSUPPORTED_VERSION, "Unsupported protocol version",
                          {"supported": [MODERN, *LEGACY], "requested": version}, status=400)
        if header_version != version:
            return _error(id_, HEADER_MISMATCH, "Header mismatch: MCP-Protocol-Version does not match the body",
                          status=400)
        if request.headers.get("mcp-method") != method:
            return _error(id_, HEADER_MISMATCH, "Header mismatch: Mcp-Method is missing or does not match the body",
                          status=400)
        if method in ("tools/call", "resources/read", "prompts/get"):
            body_name = params.get("name") if method != "resources/read" else params.get("uri")
            if _decode_header(request.headers.get("mcp-name")) != body_name:
                return _error(id_, HEADER_MISMATCH, "Header mismatch: Mcp-Name is missing or does not match the body",
                              status=400)
        era = _Era(True, MODERN)
    else:
        version = header_version or "2025-03-26"
        if method != "initialize" and version not in LEGACY:
            return _error(id_, INVALID_REQUEST, f"Unsupported MCP-Protocol-Version: {version}",
                          {"supported": [MODERN, *LEGACY]}, status=400)
        era = _Era(False, version)

    # ── auth (every request: the protocol is stateless) ──
    try:
        caller = await common.authenticate(request, db)
        caller.require("agents:read")
    except AuthError as exc:
        return _auth_response(exc, id_)

    if agent_id and not await common.exposed_agents(db, caller, "mcp", agent_id):
        return _error(id_, INVALID_PARAMS, "This agent doesn't exist or isn't available over MCP for this key",
                      status=404)

    if is_notification:  # notifications/initialized, notifications/cancelled…
        return Response(status_code=202)

    # ── methods ──
    if method == "initialize" and not era.modern:
        requested = params.get("protocolVersion")
        negotiated = requested if requested in LEGACY else LEGACY[0]
        return _ok(id_, era, {"protocolVersion": negotiated, "capabilities": CAPABILITIES,
                              "serverInfo": SERVER_INFO, "instructions": INSTRUCTIONS})
    if method == "ping" and not era.modern:
        return _ok(id_, era, {})
    if method == "server/discover" and era.modern:
        return _ok(id_, era, {"supportedVersions": [MODERN, *LEGACY],
                              "capabilities": CAPABILITIES,
                              "instructions": INSTRUCTIONS, "ttlMs": 300_000, "cacheScope": "private"})
    if method == "tools/list":
        _, tools = await _tools(db, caller, agent_id, era)
        result: dict = {"tools": tools}
        if era.modern:
            result.update(ttlMs=60_000, cacheScope="private")  # the list depends on the caller's key
        return _ok(id_, era, result)
    if method == "tools/call":
        return await _call_tool(request, db, caller, agent_id, era, id_, params)
    if method == "resources/list":
        _, tools = await _tools(db, caller, agent_id, era)
        has_ui = any("_meta" in t for t in tools)
        return _ok(id_, era, {"resources": [mcp_app.resource()] if has_ui else []})
    if method == "resources/templates/list":
        return _ok(id_, era, {"resourceTemplates": []})
    if method == "resources/read":
        if params.get("uri") != mcp_app.URI:
            return _error(id_, RESOURCE_NOT_FOUND, "Resource not found", {"uri": params.get("uri")})
        return _ok(id_, era, mcp_app.resource_contents())
    return _error(id_, METHOD_NOT_FOUND, f"Method not found: {method}", status=404 if era.modern else 200)


async def _call_tool(request: Request, db: AsyncSession, caller: Caller, agent_id: str | None, era: _Era,
                     id_: Any, params: dict) -> Response:
    name = params.get("name")
    args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
    named, _ = await _tools(db, caller, agent_id, era)
    if name != GET_RUN_RESULT and name not in named:
        return _error(id_, INVALID_PARAMS, f"Unknown tool: {name}")
    try:
        caller.require("runs:create" if name != GET_RUN_RESULT else "runs:read")
    except AuthError as exc:
        return _auth_response(exc, id_)

    base = common.public_base(request)
    if name == GET_RUN_RESULT:
        run_id = args.get("run_id")
        if not isinstance(run_id, str) or not run_id:
            return _error(id_, INVALID_PARAMS, "get_run_result needs a run_id")
        try:
            await common.run_result(db, run_id, caller.user.id, base)  # ownership check before waiting
        except CallError as exc:
            return _ok(id_, era, _tool_result(era, error=str(exc)))
    else:
        agent = named[name]
        unknown = set(args) - {"task", "conversation_id", "deep_research"}
        if unknown or not isinstance(args.get("task"), str):
            return _error(id_, INVALID_PARAMS, "Arguments: 'task' (string) is required; allowed: task, "
                                               "conversation_id, deep_research")
        if (agent.approval_config or {}).get("enabled") or has_approval_step(agent.pipeline):
            return _ok(id_, era, _tool_result(era, error=(
                "This agent needs human approvals, which can't be given over MCP yet.")))
        depth = args.get("deep_research")
        from app.core.research import allowed_depths
        if depth is not None and depth not in allowed_depths(caller.user.tier):
            return _ok(id_, era, _tool_result(era, error=f"deep_research '{depth}' isn't available on this plan."))
        try:
            turn = await common.start_turn(db, caller, agent, args["task"], origin="mcp",
                                           conversation_id=args.get("conversation_id"), research_depth=depth)
        except CallError as exc:
            return _ok(id_, era, _tool_result(era, error=str(exc)))
        run_id = turn.run_id

    wait = get_settings().MCP_SYNC_WAIT_SECONDS
    token = (params.get("_meta") or {}).get("progressToken")
    wants_sse = "text/event-stream" in (request.headers.get("accept") or "")
    user_id = caller.user.id

    async def final() -> dict:
        async with AsyncSessionFactory() as s:
            result = await common.run_result(s, run_id, user_id, base)
            artifacts = await mcp_app.run_artifacts(s, run_id, user_id)
        return {"jsonrpc": "2.0", "id": id_, "result": _result(era, _tool_result(era, result, artifacts=artifacts))}

    if not wants_sse:
        await common.wait_for_run(run_id, wait)
        return JSONResponse(await final())

    async def stream() -> AsyncIterator[str]:
        queue: asyncio.Queue = asyncio.Queue()
        counter = {"n": 0}

        async def on_event(event: str, data: dict) -> None:
            text = common.progress_message(event, data)
            if token is not None and text:
                counter["n"] += 1
                await queue.put({"jsonrpc": "2.0", "method": "notifications/progress",
                                 "params": {"progressToken": token, "progress": counter["n"], "message": text}})

        waiter = asyncio.create_task(common.wait_for_run(run_id, wait, on_event))
        getter: asyncio.Task | None = None
        try:
            while not waiter.done():
                getter = getter or asyncio.create_task(queue.get())
                done, _ = await asyncio.wait({waiter, getter}, timeout=15, return_when=asyncio.FIRST_COMPLETED)
                if getter in done:
                    yield f"event: message\ndata: {json.dumps(getter.result())}\n\n"
                    getter = None
                elif not done:
                    yield ":\n\n"  # keep-alive through proxies
            if getter is not None and getter.done():
                yield f"event: message\ndata: {json.dumps(getter.result())}\n\n"
                getter = None
            while not queue.empty():
                yield f"event: message\ndata: {json.dumps(queue.get_nowait())}\n\n"
            yield f"event: message\ndata: {json.dumps(await final())}\n\n"
        finally:
            waiter.cancel()  # the client went away: stop waiting (the run itself carries on)
            if getter is not None:
                getter.cancel()

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
