"""Approvals nobody waits for any more, on real Postgres (docs/APPROVAL_CARD_PLAN.md
B1): the paused-run sweep expires them — a paused run's past its deadline, an
inline wait's a minute later (its worker may have died), any of a run that has
ended — and leaves the ones still waited for alone. Also the tool names the
approval notifications use (core/tool_label). Skipped unless TEST_PG_URL is set."""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

PG_URL = os.environ.get("TEST_PG_URL")
pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


@pytest.fixture(scope="module")
def migrated():
    backend = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=backend,
                   env={**os.environ, "DATABASE_URL": PG_URL}, check=True, capture_output=True)
    yield


class FakeRedis:
    async def set(self, *_a: Any, **_kw: Any) -> bool:
        return True  # the sweep's lock is always free


@pytest_asyncio.fixture()
async def env(migrated, monkeypatch):
    from app.models.agent import Agent
    from app.models.user import User
    from app.workers import tasks

    engine = create_async_engine(PG_URL)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as db:
        user = User(email=f"{uuid.uuid4().hex[:10]}@expiry.test", name="u", tier="pro", credits=10,
                    is_active=True, is_verified=True)
        db.add(user)
        await db.flush()
        agent = Agent(user_id=user.id, name="Browser", system_prompt="s")
        db.add(agent)
        await db.commit()
    resumed: list[str] = []

    async def get_redis() -> FakeRedis:
        return FakeRedis()

    monkeypatch.setattr(tasks.infra, "_get_session_factory", lambda: factory)
    monkeypatch.setattr(tasks.infra, "_get_redis", get_redis)
    monkeypatch.setattr(tasks.resume_agent_run_task, "delay", lambda run_id: resumed.append(run_id))
    try:
        yield {"factory": factory, "user": user, "agent": agent, "resumed": resumed}
    finally:
        async with factory() as db:
            await db.execute(delete(User).where(User.id == user.id))  # cascades to its runs and approvals
            await db.commit()
        await engine.dispose()


async def _approval(env: dict, run_status: str, *, asked_ago: int, timeout: int = 300) -> tuple[str, str]:
    """A run in *run_status* with a pending approval asked *asked_ago* seconds ago."""
    from app.models.approval_request import ApprovalRequest
    from app.models.run import Run
    async with env["factory"]() as db:
        run = Run(agent_id=env["agent"].id, user_id=env["user"].id, task="t", status=run_status)
        db.add(run)
        await db.flush()
        ap = ApprovalRequest(run_id=run.id, user_id=env["user"].id, agent_id=env["agent"].id, step=1,
                             tool_name="browser", tool_input={"action": "click"}, timeout_seconds=timeout,
                             created_at=datetime.now(timezone.utc) - timedelta(seconds=asked_ago))
        db.add(ap)
        await db.commit()
        return run.id, ap.id


async def _status(env: dict, approval_id: str) -> str:
    from app.models.approval_request import ApprovalRequest
    async with env["factory"]() as db:
        return (await db.execute(
            select(ApprovalRequest.status).where(ApprovalRequest.id == approval_id))).scalar_one()


async def test_sweep_expires_what_nobody_waits_for_and_keeps_the_rest(env):
    from app.models.run import RunStatus
    from app.workers import tasks

    _, run_ended = await _approval(env, RunStatus.TIMEOUT, asked_ago=10)          # its worker hit the time limit
    _, inline_late = await _approval(env, RunStatus.RUNNING, asked_ago=600)       # deadline + grace passed
    _, inline_grace = await _approval(env, RunStatus.RUNNING, asked_ago=330)      # past deadline, within the minute
    _, inline_fresh = await _approval(env, RunStatus.RUNNING, asked_ago=10)
    paused_run, paused_late = await _approval(env, RunStatus.WAITING_APPROVAL, asked_ago=310)
    _, paused_fresh = await _approval(env, RunStatus.WAITING_APPROVAL, asked_ago=10)

    await tasks.recovery._process_paused_runs()

    assert await _status(env, run_ended) == "expired"
    assert await _status(env, inline_late) == "expired"
    assert await _status(env, paused_late) == "expired"
    for still_waited in (inline_grace, inline_fresh, paused_fresh):
        assert await _status(env, still_waited) == "pending"
    # The paused run whose approval expired goes on (without the tool).
    assert env["resumed"] == [paused_run]


async def test_tool_label_reads_like_the_tools_list(env):
    from app.core.tool_label import tool_label
    from app.models.mcp_server import McpServer, McpServerTool
    from app.models.tool import Tool

    name = f"zz_{uuid.uuid4().hex[:8]}"
    handle = uuid.uuid4().hex[:6]
    async with env["factory"]() as db:
        db.add(Tool(name=name, display_name="Zed Sender", description="d", input_schema={}))
        server = McpServer(user_id=env["user"].id, name="Helpdesk", url="https://mcp.example/x", handle=handle)
        db.add(server)
        await db.flush()
        db.add(McpServerTool(server_id=server.id, name="create_ticket", call_name=f"mcp_{handle}_create_ticket"))
        await db.commit()
    try:
        async with env["factory"]() as db:
            assert await tool_label(db, name) == "Zed Sender"
            assert await tool_label(db, f"mcp_{handle}_create_ticket") == "create_ticket · Helpdesk (MCP)"
            assert await tool_label(db, f"mcp_{handle}_gone") == f"mcp_{handle}_gone"
            assert await tool_label(db, "my_custom_tool") == "my_custom_tool"
    finally:
        async with env["factory"]() as db:
            await db.execute(delete(Tool).where(Tool.name == name))
            await db.commit()
