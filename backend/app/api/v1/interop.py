"""MCP / A2A endpoints (app/interop) and the owner's settings for them."""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.api.deps import get_current_user, get_owned_agent
from app.core.agent_access import plan_of
from app.core.database import get_db
from app.interop import a2a, common, mcp
from app.models.agent import Agent
from app.models.run import Run
from app.models.user import User
from app.tools.dry_run import READ_ONLY_TOOLS

router = APIRouter()        # protocol endpoints (API-key auth inside)
config_router = APIRouter()  # owner settings under /agents (session auth)

_ALLOW_POST = {"Allow": "POST"}


# ── MCP ──────────────────────────────────────────────────────


@router.post("/mcp", summary="MCP endpoint — every agent opened to MCP", include_in_schema=False)
async def mcp_gateway(request: Request, db: AsyncSession = Depends(get_db)) -> Response:
    return await mcp.handle(request, db)


@router.post("/mcp/agents/{agent_id}", summary="MCP endpoint — one agent", include_in_schema=False)
async def mcp_agent(agent_id: str, request: Request, db: AsyncSession = Depends(get_db)) -> Response:
    return await mcp.handle(request, db, agent_id)


@router.api_route("/mcp", methods=["GET", "DELETE"], include_in_schema=False)
@router.api_route("/mcp/agents/{agent_id}", methods=["GET", "DELETE"], include_in_schema=False)
async def mcp_not_allowed(agent_id: str | None = None) -> Response:
    # No standalone SSE stream (legacy) / removed in 2026-07-28; no sessions to delete.
    return Response(status_code=405, headers=_ALLOW_POST)


# ── A2A ──────────────────────────────────────────────────────


@router.get("/a2a/agents/{agent_id}/.well-known/agent-card.json", include_in_schema=False)
async def a2a_card(agent_id: str, request: Request, db: AsyncSession = Depends(get_db)) -> Response:
    agent = await db.get(Agent, agent_id)
    if not agent or not agent.is_active or not common.interop_of(agent).get("a2a"):
        return JSONResponse({"error": "Agent card not found"}, status_code=404)
    return JSONResponse(a2a.agent_card(agent, common.public_base(request)),
                        headers={"Cache-Control": "public, max-age=300"})


@router.post("/a2a/agents/{agent_id}", include_in_schema=False)
async def a2a_endpoint(agent_id: str, request: Request, db: AsyncSession = Depends(get_db)) -> Response:
    return await a2a.handle(request, db, agent_id)


# ── owner settings ───────────────────────────────────────────

_TOOL_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


class InteropUpdate(BaseModel):
    mcp: bool = False
    a2a: bool = False
    tool_name: str | None = Field(default=None, max_length=64)
    tool_description: str | None = Field(default=None, max_length=2000)

    @field_validator("tool_name")
    @classmethod
    def _name(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        v = v.strip()
        if not _TOOL_NAME.match(v) or v == mcp.GET_RUN_RESULT:
            raise ValueError("Tool name: 1–64 characters, letters, digits, '_', '-' or '.'")
        return v


async def _interop_out(db: AsyncSession, agent: Agent, request: Request) -> dict:
    cfg = common.interop_of(agent)
    base = common.public_base(request)
    counts = dict((await db.execute(
        select(Run.origin, func.count()).where(Run.agent_id == agent.id, Run.origin.in_(("mcp", "a2a")))
        .group_by(Run.origin)
    )).all())
    side_effects = sorted(t for t in agent.tools or [] if t not in READ_ONLY_TOOLS)
    return {
        "mcp": bool(cfg.get("mcp")), "a2a": bool(cfg.get("a2a")),
        "tool_name": cfg.get("tool_name"), "tool_description": cfg.get("tool_description"),
        "effective_tool_name": common.slug_tool_name(cfg.get("tool_name") or agent.name),
        "urls": {
            "mcp_gateway": f"{base}/api/v1/mcp",
            "mcp_agent": f"{base}/api/v1/mcp/agents/{agent.id}",
            "a2a": f"{base}/api/v1/a2a/agents/{agent.id}",
            "a2a_card": f"{base}/api/v1/a2a/agents/{agent.id}/.well-known/agent-card.json",
        },
        "calls": {"mcp": counts.get("mcp", 0), "a2a": counts.get("a2a", 0)},
        "blocked_reason": ("This agent uses human approvals, which callers over MCP / A2A can't give yet."
                           if (agent.approval_config or {}).get("enabled") else None),
        "side_effect_tools": side_effects,
    }


@config_router.get("/{agent_id}/interop", summary="MCP / A2A settings of an agent")
async def get_interop(agent_id: str, request: Request, current_user: User = Depends(get_current_user),
                      db: AsyncSession = Depends(get_db)) -> dict:
    agent = await get_owned_agent(agent_id, current_user.id, db, user=current_user)
    return {"status": "success", "data": await _interop_out(db, agent, request)}


@config_router.put("/{agent_id}/interop", summary="Open an agent to MCP / A2A callers")
async def put_interop(agent_id: str, body: InteropUpdate, request: Request,
                      current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    agent = await get_owned_agent(agent_id, current_user.id, db, user=current_user)
    if agent.user_id != current_user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "NOT_OWNER", "message": "Only the agent's owner can do this"})
    if (body.mcp or body.a2a) and await plan_of(db, agent, current_user) == "free":
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            {"code": "PLAN", "message": "MCP / A2A access requires a Pro or Business plan."})
    if (body.mcp or body.a2a) and (agent.approval_config or {}).get("enabled"):
        raise HTTPException(status.HTTP_409_CONFLICT, {"code": "APPROVALS_ENABLED", "message": (
            "This agent uses human approvals, which callers over MCP / A2A can't give yet. "
            "Turn approvals off to open it.")})
    agent.interop = {"mcp": body.mcp, "a2a": body.a2a, "tool_name": body.tool_name,
                     "tool_description": (body.tool_description or "").strip() or None}
    flag_modified(agent, "interop")
    await db.commit()
    await db.refresh(agent)
    return {"status": "success", "data": await _interop_out(db, agent, request)}
