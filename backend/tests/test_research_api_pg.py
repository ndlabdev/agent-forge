"""Deep Research API on real Postgres (run creation takes a pg advisory lock):
plan drafting, runs from a reviewed plan, plan limits, and research turns in
chat. The planner LLM and Celery dispatch are faked. Skipped unless
TEST_PG_URL is set (see test_kb_hybrid_pg)."""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

PG_URL = os.environ.get("TEST_PG_URL")
pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]

PLAN = {
    "title": "Thị trường xe điện", "language": "vi", "objective": "Đánh giá thị trường ô tô điện",
    "subquestions": [{"question": "Thị phần?", "queries": ["thị phần ô tô điện 2026", "EV share Vietnam 2026"]}],
    "clarifications": [{"question": "Ô tô hay cả xe máy?", "assumption": "Chỉ ô tô"}],
}


@pytest.fixture(scope="module")
def migrated():
    backend = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=backend,
                   env={**os.environ, "DATABASE_URL": PG_URL}, check=True, capture_output=True)
    yield


@pytest_asyncio.fixture()
async def db(migrated) -> AsyncGenerator[AsyncSession, None]:
    engine = create_async_engine(PG_URL)
    async with engine.connect() as conn:
        trans = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint")
        yield session
        await session.close()
        await trans.rollback()
    await engine.dispose()


@pytest_asyncio.fixture()
async def ctx(db, monkeypatch):
    """A Pro user with an agent and a chat session, an API client acting as
    them, and recorders for planner calls and task dispatch."""
    from app import create_app
    from app.api.deps import get_current_user, get_current_user_or_api_key
    from app.core.database import get_db
    from app.core.rate_limit import run_rate_limit
    from app.core.research import planner
    from app.models.agent import Agent
    from app.models.chat import ChatSession
    from app.models.user import User
    from app.workers import tasks

    user = User(email=f"{uuid.uuid4().hex[:8]}@t.test", name="u", tier="pro", credits=100,
                is_active=True, is_verified=True)
    db.add(user)
    await db.flush()
    agent = Agent(user_id=user.id, name="R", system_prompt="s", model_preference="auto")
    db.add(agent)
    await db.flush()
    session = ChatSession(user_id=user.id, agent_id=agent.id, title="t")
    db.add(session)
    await db.commit()

    calls: dict = {"plans": [], "runs": [], "chats": []}

    async def fake_make_plan(llm, question, depth, *, context="", answers=None):
        calls["plans"].append({"question": question, "depth": depth.name, "answers": answers, "model": llm.smart_model})
        return {**PLAN, "clarifications": [] if answers else PLAN["clarifications"]}

    monkeypatch.setattr(planner, "make_plan", fake_make_plan)
    monkeypatch.setattr(tasks.run_agent_task, "delay", lambda run_id: calls["runs"].append(run_id))
    monkeypatch.setattr(tasks.run_chat_message_task, "delay", lambda msg_id: calls["chats"].append(msg_id))

    app = create_app()
    current = {"user": user}

    async def _get_db():
        yield db

    async def _no_limit():
        return None
    app.dependency_overrides[get_db] = _get_db
    app.dependency_overrides[get_current_user] = lambda: current["user"]
    app.dependency_overrides[get_current_user_or_api_key] = lambda: current["user"]
    app.dependency_overrides[run_rate_limit] = _no_limit
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield type("Ctx", (), {"client": client, "user": user, "agent": agent, "session": session,
                               "calls": calls, "db": db, "current": current})
    app.dependency_overrides.clear()


async def test_plan_endpoint_drafts_without_creating_a_run(ctx):
    from app.models.run import Run
    r = await ctx.client.post(f"/api/v1/agents/{ctx.agent.id}/research/plan",
                              json={"task": "Thị trường xe điện Việt Nam 2026", "depth": "standard"})
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["plan"]["clarifications"][0]["assumption"] == "Chỉ ô tô"
    assert data["limits"] == {"max_subquestions": 5, "queries_per_subquestion": 3}
    assert data["credits"] > 0 and data["credits"] % 12 == 0  # model credits × 12 (standard)
    assert ctx.calls["plans"][0]["depth"] == "standard"
    runs = (await ctx.db.execute(select(Run).where(Run.user_id == ctx.user.id))).scalars().all()
    assert runs == []  # planning holds no run and no credits

    r = await ctx.client.post(f"/api/v1/agents/{ctx.agent.id}/research/plan", json={
        "task": "x", "answers": [{"question": "Ô tô hay cả xe máy?", "answer": "Chỉ ô tô"}]})
    assert r.json()["data"]["plan"]["clarifications"] == []
    assert ctx.calls["plans"][1]["answers"] == [{"question": "Ô tô hay cả xe máy?", "answer": "Chỉ ô tô"}]


async def test_plan_endpoint_respects_plan_depths(ctx):
    r = await ctx.client.post(f"/api/v1/agents/{ctx.agent.id}/research/plan", json={"task": "x", "depth": "deep"})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "RESEARCH_DEPTH_NOT_ALLOWED"
    assert ctx.calls["plans"] == []  # refused before any LLM call


async def test_run_from_reviewed_plan_stores_it_cleaned(ctx):
    from app.models.run import Run
    edited = {**PLAN, "title": "  Edited  ", "subquestions": [
        {"question": "Thị phần ô tô điện?", "queries": ["a", "a", "b"]}]}
    edited.pop("clarifications")
    r = await ctx.client.post(f"/api/v1/agents/{ctx.agent.id}/run", json={
        "task": "Thị trường xe điện", "mode": "research",
        "research": {"depth": "quick", "plan": edited, "answers": [{"question": "Ô tô?", "answer": "Có"}]}})
    assert r.status_code == 201, r.text
    run = (await ctx.db.execute(select(Run).where(Run.id == r.json()["data"]["id"]))).scalar_one()
    assert run.mode == "research" and ctx.calls["runs"] == [run.id]
    assert run.research["plan"]["title"] == "Edited"
    assert run.research["plan"]["subquestions"] == [{"question": "Thị phần ô tô điện?", "queries": ["a", "b"]}]
    assert run.research["answers"] == [{"question": "Ô tô?", "answer": "Có"}]


async def test_plan_beyond_depth_rejected(ctx):
    plan = {"objective": "O", "subquestions": [{"question": f"q{i}", "queries": ["x"]} for i in range(4)]}
    r = await ctx.client.post(f"/api/v1/agents/{ctx.agent.id}/run", json={
        "task": "x", "mode": "research", "research": {"depth": "quick", "plan": plan}})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "RESEARCH_PLAN_INVALID"
    assert "at most 3 sub-questions" in r.json()["detail"]["message"] and ctx.calls["runs"] == []


async def test_chat_research_turn(ctx):
    from app.models.chat import ChatMessage
    from app.models.run import Run
    r = await ctx.client.post(f"/api/v1/chat/sessions/{ctx.session.id}/messages", json={
        "content": "Nghiên cứu sâu thị trường này", "research": {"depth": "quick"}})
    assert r.status_code == 201, r.text
    run_id = r.json()["data"]["run_id"]
    run = (await ctx.db.execute(select(Run).where(Run.id == run_id))).scalar_one()
    assert run.mode == "research" and run.research == {"depth": "quick", "include_kb": True}
    assistant = (await ctx.db.execute(select(ChatMessage).where(ChatMessage.run_id == run_id))).scalar_one()
    assert ctx.calls["chats"] == [assistant.id] and ctx.calls["runs"] == []  # chat worker, not run_agent

    # Pro can't run deep research in chat either
    r = await ctx.client.post(f"/api/v1/chat/sessions/{ctx.session.id}/messages", json={
        "content": "x", "research": {"depth": "deep"}})
    assert r.status_code == 403


async def test_chat_research_refuses_attachments(ctx):
    r = await ctx.client.post(f"/api/v1/chat/sessions/{ctx.session.id}/messages", json={
        "content": "x", "research": {"depth": "quick"}, "attachments_run_id": str(uuid.uuid4())})
    # No such run → no attachments → allowed; with real attachments it is refused.
    assert r.status_code == 201
    from app.models.run import Run
    att_run = Run(agent_id=ctx.agent.id, user_id=ctx.user.id, task="u",
                  attachments=[{"id": "1", "filename": "a.pdf", "content_type": "application/pdf",
                                "size": 1, "storage_path": "x", "source": "upload"}])
    ctx.db.add(att_run)
    await ctx.db.commit()
    r = await ctx.client.post(f"/api/v1/chat/sessions/{ctx.session.id}/messages", json={
        "content": "x", "research": {"depth": "quick"}, "attachments_run_id": att_run.id})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "RESEARCH_NO_ATTACHMENTS"
