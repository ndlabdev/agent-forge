"""A2A server (JSON-RPC binding): an agent takes tasks from other agents
(docs/features/agent-interop.md §3).

Serves A2A 1.0 and 0.3 on one URL, chosen per request by `A2A-Version`
(empty = 0.3, as the spec requires). 1.0: PascalCase methods, parts without
`kind`, `TASK_STATE_*` enums, stream items wrapped as {"task"|"statusUpdate"|
"artifactUpdate"}. 0.3: `message/send`…, `kind` discriminators, lowercase
states. A task is a run; its contextId is the conversation (chat session).
The answer is an Artifact (spec §3.7), sources ride along as a data part.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, AsyncIterator

from fastapi import Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.pipeline import has_approval_step
from app.config import get_settings
from app.core.database import AsyncSessionFactory
from app.interop import common
from app.interop.common import AuthError, CallError, Caller
from app.models.agent import Agent
from app.models.chat import ChatMessage, ChatSession
from app.models.run import Run, RunStatus

logger = logging.getLogger(__name__)

SUPPORTED = ("1.0", "0.3")
# Blocking SendMessage waits for the run to finish (spec: blocking is the
# default); bounded by the longest a run may take (Deep Research deadline).
_BLOCKING_LIMIT = 1_500

PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS, INTERNAL = -32700, -32600, -32601, -32602, -32603
TASK_NOT_FOUND, TASK_NOT_CANCELABLE, PUSH_NOT_SUPPORTED, UNSUPPORTED_OPERATION = -32001, -32002, -32003, -32004
CONTENT_TYPE_NOT_SUPPORTED, EXTENDED_CARD_NOT_CONFIGURED, VERSION_NOT_SUPPORTED = -32005, -32007, -32009

_METHODS_V1 = {
    "SendMessage": "send", "SendStreamingMessage": "stream", "GetTask": "get", "ListTasks": "list",
    "CancelTask": "cancel", "SubscribeToTask": "subscribe", "GetExtendedAgentCard": "extended_card",
    "CreateTaskPushNotificationConfig": "push", "GetTaskPushNotificationConfig": "push",
    "ListTaskPushNotificationConfigs": "push", "DeleteTaskPushNotificationConfig": "push",
}
_METHODS_V03 = {
    "message/send": "send", "message/stream": "stream", "tasks/get": "get", "tasks/cancel": "cancel",
    "tasks/resubscribe": "subscribe", "agent/getAuthenticatedExtendedCard": "extended_card",
    "tasks/pushNotificationConfig/set": "push", "tasks/pushNotificationConfig/get": "push",
    "tasks/pushNotificationConfig/list": "push", "tasks/pushNotificationConfig/delete": "push",
}
_STATE_V1 = {"submitted": "TASK_STATE_SUBMITTED", "working": "TASK_STATE_WORKING", "completed": "TASK_STATE_COMPLETED",
             "failed": "TASK_STATE_FAILED", "canceled": "TASK_STATE_CANCELED", "input-required": "TASK_STATE_INPUT_REQUIRED"}
_TERMINAL = {"completed", "failed", "canceled", "rejected"}


def _version(request: Request) -> str | None:
    raw = (request.headers.get("a2a-version") or request.query_params.get("A2A-Version") or "").strip()
    if not raw:
        return "0.3"
    major_minor = ".".join(raw.split(".")[:2])
    return major_minor if major_minor in SUPPORTED else None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _err(id_: Any, code: int, message: str, status: int = 200, data: Any = None, headers: dict | None = None) -> JSONResponse:
    err: dict = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return JSONResponse({"jsonrpc": "2.0", "id": id_, "error": err}, status_code=status, headers=headers)


class _Shape:
    """Wire format of one protocol version."""

    def __init__(self, version: str) -> None:
        self.v1 = version == "1.0"

    def state(self, s: str) -> str:
        return _STATE_V1[s] if self.v1 else s

    def role(self, r: str) -> str:
        return ("ROLE_USER" if r == "user" else "ROLE_AGENT") if self.v1 else r

    def text(self, t: str) -> dict:
        return {"text": t} if self.v1 else {"kind": "text", "text": t}

    def data(self, d: Any) -> dict:
        return {"data": d, "mediaType": "application/json"} if self.v1 else {"kind": "data", "data": d}

    def message(self, role: str, parts: list[dict], context_id: str | None, task_id: str | None,
                message_id: str | None = None) -> dict:
        m: dict = {"messageId": message_id or str(uuid.uuid4()), "role": self.role(role), "parts": parts}
        if context_id:
            m["contextId"] = context_id
        if task_id:
            m["taskId"] = task_id
        if not self.v1:
            m["kind"] = "message"
        return m

    def wrap(self, kind: str, obj: dict) -> dict:
        """A SendMessage / stream item: 1.0 wraps by member name, 0.3 tags with kind."""
        if self.v1:
            return {kind: obj}
        tag = {"task": "task", "message": "message", "statusUpdate": "status-update",
               "artifactUpdate": "artifact-update"}[kind]
        return {**obj, "kind": tag}


def _parse_parts(parts: Any) -> str:
    """Text the agent works on, from text and data parts. Files → error."""
    if not isinstance(parts, list) or not parts:
        raise ValueError("message.parts must be a non-empty list")
    chunks: list[str] = []
    for p in parts:
        if not isinstance(p, dict):
            raise ValueError("invalid part")
        kind = p.get("kind")
        if "text" in p and kind in (None, "text"):
            chunks.append(str(p["text"]))
        elif "data" in p and kind in (None, "data"):
            chunks.append(json.dumps(p["data"], ensure_ascii=False))
        elif kind == "file" or any(k in p for k in ("raw", "url", "file")):
            raise LookupError("file parts")
        else:
            raise ValueError("unknown part type")
    return "\n\n".join(c for c in chunks if c.strip())


# ── card ─────────────────────────────────────────────────────


def agent_card(agent: Agent, base: str) -> dict:
    """1.0 card (supportedInterfaces, securitySchemes…) that also carries the
    0.3 connection fields, so clients of either version can read it."""
    url = f"{base}/api/v1/a2a/agents/{agent.id}"
    interop = common.interop_of(agent)
    desc = (interop.get("tool_description") or agent.description or f"The {agent.name} agent.").strip()
    return {
        "name": agent.name,
        "description": desc,
        "version": str(agent.version or 1),
        "supportedInterfaces": [
            {"url": url, "protocolBinding": "JSONRPC", "protocolVersion": "1.0"},
            {"url": url, "protocolBinding": "JSONRPC", "protocolVersion": "0.3"},
        ],
        "provider": {"organization": "Heedpilot", "url": get_settings().FRONTEND_URL},
        "capabilities": {"streaming": True, "pushNotifications": False, "extendedAgentCard": False},
        "securitySchemes": {
            "bearer": {"httpAuthSecurityScheme": {"scheme": "Bearer", "description": "Heedpilot platform API key (af_…)"}},
            "apiKey": {"apiKeySecurityScheme": {"location": "header", "name": "X-API-Key"}},
        },
        "securityRequirements": [{"schemes": {"bearer": {"list": []}}}, {"schemes": {"apiKey": {"list": []}}}],
        "defaultInputModes": ["text/plain", "application/json"],
        "defaultOutputModes": ["text/plain", "application/json"],
        "skills": [{
            "id": common.slug_tool_name(interop.get("tool_name") or agent.name),
            "name": agent.name,
            "description": desc + (" Long research tasks: use streaming or returnImmediately and poll GetTask."),
            "tags": ["heedpilot"],
            "examples": [],
        }],
        # A2A 0.3 connection fields (read by 0.3 clients; 1.0 clients ignore them)
        "url": url,
        "preferredTransport": "JSONRPC",
        "protocolVersion": "0.3.0",
    }


# ── task objects ─────────────────────────────────────────────


def _state_of(run: Run) -> str:
    return {RunStatus.PENDING: "submitted", RunStatus.RUNNING: "working", RunStatus.SUCCESS: "completed",
            RunStatus.ERROR: "failed", RunStatus.TIMEOUT: "failed", RunStatus.CANCELLED: "canceled",
            RunStatus.WAITING_APPROVAL: "working"}.get(run.status, "working")


async def _task(db: AsyncSession, shape: _Shape, run: Run, context_id: str | None,
                history_length: int | None = None, include_artifacts: bool = True) -> dict:
    state = _state_of(run)
    status: dict = {"state": shape.state(state), "timestamp": (run.completed_at or run.started_at or run.created_at
                                                              or datetime.now(timezone.utc)).isoformat()}
    if state == "failed":
        status["message"] = shape.message("agent", [shape.text(run.error_message or "The agent run failed.")],
                                          context_id, run.id)
    task: dict = {"id": run.id, "contextId": context_id, "status": status}
    if not shape.v1:
        task["kind"] = "task"
    if include_artifacts and state == "completed":
        task["artifacts"] = [_artifact(shape, run)]
    if history_length != 0:
        task["history"] = [shape.message("user", [shape.text(run.task)], context_id, run.id,
                                         message_id=f"{run.id}-request")]
    return task


def _artifact(shape: _Shape, run: Run) -> dict:
    parts = [shape.text(run.result or "")]
    sources = [{k: v for k, v in {"id": s.get("id"), "title": s.get("title") or s.get("filename"),
                                  "url": s.get("url")}.items() if v} for s in run.sources or []]
    if run.output is not None:
        parts.append(shape.data({"output": run.output}))
    if sources:
        parts.append(shape.data({"sources": sources}))
    return {"artifactId": f"{run.id}-answer", "name": "answer", "parts": parts}


async def _owned_task(db: AsyncSession, caller: Caller, agent: Agent, task_id: Any) -> tuple[Run, str | None] | None:
    if not isinstance(task_id, str):
        return None
    run = (await db.execute(select(Run).where(
        Run.id == task_id, Run.user_id == caller.user.id, Run.agent_id == agent.id, Run.origin == "a2a",
    ))).scalar_one_or_none()
    if run is None:
        return None
    ctx = (await db.execute(select(ChatMessage.session_id).where(ChatMessage.run_id == run.id))).scalar_one_or_none()
    return run, ctx


# ── entry point ──────────────────────────────────────────────


async def handle(request: Request, db: AsyncSession, agent_id: str) -> Response:
    body = await request.body()
    if len(body) > get_settings().INTEROP_MAX_BODY_BYTES:
        return _err(None, INVALID_REQUEST, "Request body too large", status=413)
    try:
        msg = json.loads(body or b"null")
    except ValueError:
        return _err(None, PARSE_ERROR, "Parse error", status=400)
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        return _err(msg.get("id") if isinstance(msg, dict) else None, INVALID_REQUEST, "Invalid request", status=400)
    id_, method = msg.get("id"), msg["method"]
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

    version = _version(request)
    if version is None:
        return _err(id_, VERSION_NOT_SUPPORTED, "A2A version not supported", data={"supported": list(SUPPORTED)},
                    status=400)
    shape = _Shape(version)
    op = (_METHODS_V1 if shape.v1 else _METHODS_V03).get(method)
    if op is None:
        return _err(id_, METHOD_NOT_FOUND, f"Method not found: {method} (A2A {version})")

    try:
        caller = await common.authenticate(request, db)
        caller.require("runs:create" if op in ("send", "stream") else "runs:read")
    except AuthError as exc:
        return _err(id_, INVALID_REQUEST, exc.message, status=exc.status, data={"code": exc.code},
                    headers={"WWW-Authenticate": "Bearer"})
    agents = await common.exposed_agents(db, caller, "a2a", agent_id)
    if not agents:
        return _err(id_, INVALID_PARAMS, "This agent doesn't exist or isn't available over A2A for this key", status=404)
    agent = agents[0]

    if op == "push":
        return _err(id_, PUSH_NOT_SUPPORTED, "Push notifications are not supported")
    if op == "extended_card":
        return _err(id_, EXTENDED_CARD_NOT_CONFIGURED, "No extended agent card")
    if op in ("send", "stream"):
        return await _send(request, db, caller, agent, shape, id_, params, stream=op == "stream")
    if op == "get":
        found = await _owned_task(db, caller, agent, params.get("id"))
        if not found:
            return _err(id_, TASK_NOT_FOUND, "Task not found")
        return JSONResponse({"jsonrpc": "2.0", "id": id_, "result": await _task(
            db, shape, found[0], found[1], history_length=params.get("historyLength"))})
    if op == "list":
        return await _list(db, caller, agent, shape, id_, params)
    if op == "cancel":
        found = await _owned_task(db, caller, agent, params.get("id"))
        if not found:
            return _err(id_, TASK_NOT_FOUND, "Task not found")
        reason = ("The task has already finished" if _state_of(found[0]) in _TERMINAL
                  else "Running tasks can't be cancelled yet")
        return _err(id_, TASK_NOT_CANCELABLE, reason)
    if op == "subscribe":
        found = await _owned_task(db, caller, agent, params.get("id"))
        if not found:
            return _err(id_, TASK_NOT_FOUND, "Task not found")
        run, ctx = found
        if _state_of(run) in _TERMINAL:
            return _err(id_, UNSUPPORTED_OPERATION, "The task has already finished")
        first = await _task(db, shape, run, ctx)
        return _stream_response(_events(shape, id_, caller.user.id, run.id, ctx, first))
    return _err(id_, METHOD_NOT_FOUND, f"Method not found: {method}")  # pragma: no cover


async def _send(request: Request, db: AsyncSession, caller: Caller, agent: Agent, shape: _Shape, id_: Any,
                params: dict, stream: bool) -> Response:
    message = params.get("message")
    if not isinstance(message, dict):
        return _err(id_, INVALID_PARAMS, "params.message is required")
    try:
        text = _parse_parts(message.get("parts"))
    except LookupError:
        return _err(id_, CONTENT_TYPE_NOT_SUPPORTED, "File parts are not supported yet — send text or data")
    except ValueError as exc:
        return _err(id_, INVALID_PARAMS, str(exc))

    context_id, task_id = message.get("contextId"), message.get("taskId")
    if task_id:  # continuing a specific task: ours finish, and a finished task takes no more messages
        found = await _owned_task(db, caller, agent, task_id)
        if not found:
            return _err(id_, TASK_NOT_FOUND, "Task not found")
        if context_id and context_id != found[1]:
            return _err(id_, INVALID_PARAMS, "contextId does not match the task's context")
        return _err(id_, UNSUPPORTED_OPERATION, "This task takes no further messages — send a new message with "
                                                "its contextId to continue the conversation")
    if context_id:
        session = await db.get(ChatSession, context_id) if isinstance(context_id, str) else None
        if not session or session.user_id != caller.user.id or session.agent_id != agent.id:
            # spec §3.4.1: reject, never mint a different contextId
            return _err(id_, INVALID_PARAMS, "Unknown contextId — omit it to start a new conversation")
    if (agent.approval_config or {}).get("enabled") or has_approval_step(agent.pipeline):
        return _err(id_, UNSUPPORTED_OPERATION, "This agent needs human approvals, which A2A callers can't give yet")

    try:
        turn = await common.start_turn(db, caller, agent, text, origin="a2a", conversation_id=context_id)
    except CallError as exc:
        # A business failure is a rejected task, not a protocol error.
        task = {"id": str(uuid.uuid4()), "contextId": context_id or None,
                "status": {"state": "TASK_STATE_REJECTED" if shape.v1 else "rejected", "timestamp": _now(),
                           "message": shape.message("agent", [shape.text(str(exc))], context_id, None)}}
        if not shape.v1:
            task["kind"] = "task"
        if stream:
            async def one() -> AsyncIterator[str]:
                yield f"data: {json.dumps({'jsonrpc': '2.0', 'id': id_, 'result': shape.wrap('task', task)})}\n\n"
            return _stream_response(one())
        return JSONResponse({"jsonrpc": "2.0", "id": id_, "result": shape.wrap("task", task) if shape.v1 else task})

    run = await db.get(Run, turn.run_id)
    first = await _task(db, shape, run, turn.conversation_id)
    if stream:
        return _stream_response(_events(shape, id_, caller.user.id, turn.run_id, turn.conversation_id, first))

    config = params.get("configuration") if isinstance(params.get("configuration"), dict) else {}
    # 1.0: returnImmediately; 0.3: blocking (default false there)
    immediate = bool(config.get("returnImmediately")) if shape.v1 else not config.get("blocking", False)
    if not immediate:
        await common.wait_for_run(turn.run_id, _BLOCKING_LIMIT)
        async with AsyncSessionFactory() as s:
            run = await s.get(Run, turn.run_id)
            first = await _task(s, shape, run, turn.conversation_id, history_length=config.get("historyLength"))
    return JSONResponse({"jsonrpc": "2.0", "id": id_, "result": shape.wrap("task", first) if shape.v1 else first})


async def _list(db: AsyncSession, caller: Caller, agent: Agent, shape: _Shape, id_: Any, params: dict) -> Response:
    page_size = params.get("pageSize") or 50
    if not isinstance(page_size, int) or not 1 <= page_size <= 100:
        return _err(id_, INVALID_PARAMS, "pageSize must be 1–100")
    offset = 0
    if params.get("pageToken"):
        try:
            offset = int(str(params["pageToken"]))
        except ValueError:
            return _err(id_, INVALID_PARAMS, "Invalid pageToken")
    base = select(Run, ChatMessage.session_id).outerjoin(ChatMessage, ChatMessage.run_id == Run.id).where(
        Run.user_id == caller.user.id, Run.agent_id == agent.id, Run.origin == "a2a")
    if params.get("contextId"):
        base = base.where(ChatMessage.session_id == params["contextId"])
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar() or 0
    rows = (await db.execute(base.order_by(Run.created_at.desc(), Run.id).offset(offset).limit(page_size))).all()
    tasks = [await _task(db, shape, r, ctx, history_length=params.get("historyLength"),
                         include_artifacts=bool(params.get("includeArtifacts", False))) for r, ctx in rows]
    if params.get("status"):
        tasks = [t for t in tasks if t["status"]["state"] == params["status"]]
    nxt = str(offset + page_size) if offset + page_size < total else ""
    return JSONResponse({"jsonrpc": "2.0", "id": id_, "result": {
        "tasks": tasks, "nextPageToken": nxt, "pageSize": page_size, "totalSize": total}})


def _stream_response(gen: AsyncIterator[str]) -> StreamingResponse:
    return StreamingResponse(gen, media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


async def _events(shape: _Shape, id_: Any, user_id: str, run_id: str, context_id: str | None,
                  first: dict) -> AsyncIterator[str]:
    """Task first, then status updates while it works, then the answer
    artifact and the final status; closes when the task is terminal."""

    def sse(item: dict) -> str:
        return f"data: {json.dumps({'jsonrpc': '2.0', 'id': id_, 'result': item})}\n\n"

    def status_update(state: str, text: str | None = None, final: bool = False) -> dict:
        status: dict = {"state": shape.state(state), "timestamp": _now()}
        if text:
            status["message"] = shape.message("agent", [shape.text(text)], context_id, run_id)
        event: dict = {"taskId": run_id, "contextId": context_id, "status": status}
        if not shape.v1:
            event["final"] = final
        return shape.wrap("statusUpdate", event)

    yield sse(shape.wrap("task", first))
    queue: asyncio.Queue = asyncio.Queue()

    async def on_event(event: str, data: dict) -> None:
        text = common.progress_message(event, data)
        if text:
            await queue.put(text)

    waiter = asyncio.create_task(common.wait_for_run(run_id, _BLOCKING_LIMIT, on_event))
    getter: asyncio.Task | None = None
    try:
        while not waiter.done():
            getter = getter or asyncio.create_task(queue.get())
            done, _ = await asyncio.wait({waiter, getter}, timeout=15, return_when=asyncio.FIRST_COMPLETED)
            if getter in done:
                yield sse(status_update("working", getter.result()))
                getter = None
            elif not done:
                yield ":\n\n"  # keep-alive
        async with AsyncSessionFactory() as db:
            run = await db.get(Run, run_id)
        state = _state_of(run)
        if state == "completed":
            art: dict = {"taskId": run_id, "contextId": context_id, "artifact": _artifact(shape, run),
                         "append": False, "lastChunk": True}
            yield sse(shape.wrap("artifactUpdate", art))
            yield sse(status_update("completed", final=True))
        elif state == "failed":
            yield sse(status_update("failed", run.error_message or "The agent run failed.", final=True))
        else:  # still running at the limit
            yield sse(status_update("working", "Still working — poll GetTask for the result.", final=True))
    finally:
        waiter.cancel()
        if getter is not None:
            getter.cancel()
