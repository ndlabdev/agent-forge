"""Learned Examples API on in-memory SQLite (same harness as test_approvals_api).
Embeddings are disabled by conftest, so new examples stay un-indexed."""

from __future__ import annotations

import uuid
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import JSON, event
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.deps import get_current_user
from app.core.database import Base, get_db
from app.models.agent import Agent
from app.models.run import Run, RunStatus
from app.models.user import User

engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)


@event.listens_for(engine.sync_engine, "connect")
def _fk_on(dbapi_conn, _):
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


OWNER_ID = str(uuid.uuid4())
OTHER_ID = str(uuid.uuid4())


def _user(uid: str) -> User:
    return User(id=uid, email=f"{uid[:8]}@example.com", name="U", tier="pro", credits=10,
                is_active=True, is_admin=False, is_verified=True)


@pytest_asyncio.fixture(scope="module", autouse=True)
async def _tables():
    from sqlalchemy.dialects.postgresql import JSONB
    for table in Base.metadata.tables.values():
        for col in table.columns:
            if isinstance(col.type, JSONB):
                col.type = JSON()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


@pytest_asyncio.fixture()
async def db() -> AsyncGenerator[AsyncSession, None]:
    async with engine.connect() as conn:
        trans = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)
        session.add_all([_user(OWNER_ID), _user(OTHER_ID)])
        await session.flush()
        yield session
        await session.close()
        await trans.rollback()


@pytest_asyncio.fixture()
async def client(db: AsyncSession) -> AsyncGenerator[tuple[AsyncClient, dict], None]:
    from app import create_app

    app = create_app()
    current = {"user": _user(OWNER_ID)}

    async def _get_db():
        yield db

    app.dependency_overrides[get_db] = _get_db
    app.dependency_overrides[get_current_user] = lambda: current["user"]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac, current
    app.dependency_overrides.clear()


async def _agent_with_runs(db: AsyncSession) -> tuple[Agent, Run, Run, Run]:
    agent = Agent(user_id=OWNER_ID, name="Writer", system_prompt="s")
    db.add(agent)
    await db.flush()
    steps = [{"tool_calls": [{"name": "web_search", "input": {"query": "q"}, "result": "3 hits"}]}]
    liked = Run(agent_id=agent.id, user_id=OWNER_ID, task="Weekly report", status=RunStatus.SUCCESS,
                result="Report", steps=steps, rating=1)
    plain = Run(agent_id=agent.id, user_id=OWNER_ID, task="Other", status=RunStatus.SUCCESS, result="Ok")
    failed = Run(agent_id=agent.id, user_id=OWNER_ID, task="Broken", status=RunStatus.ERROR, rating=1)
    db.add_all([liked, plain, failed])
    await db.flush()
    return agent, liked, plain, failed


@pytest.mark.asyncio
async def test_create_list_toggle_delete(client, db):
    ac, _ = client
    agent, liked, _, _ = await _agent_with_runs(db)
    base = f"/api/v1/agents/{agent.id}/examples"

    r = await ac.post(base, json={"run_id": liked.id})
    assert r.status_code == 201
    ex = r.json()["data"]
    assert ex["task"] == "Weekly report" and ex["answer"] == "Report"
    assert ex["approach"].startswith("- web_search(") and ex["is_active"] is True
    assert ex["is_indexed"] is False  # embeddings disabled in tests

    r = await ac.get(base)
    assert [e["id"] for e in r.json()["data"]] == [ex["id"]]

    r = await ac.patch(f"{base}/{ex['id']}", json={"is_active": False})
    assert r.status_code == 200 and r.json()["data"]["is_active"] is False

    assert (await ac.delete(f"{base}/{ex['id']}")).status_code == 204
    assert (await ac.get(base)).json()["data"] == []
    assert (await ac.delete(f"{base}/{ex['id']}")).status_code == 404


@pytest.mark.asyncio
async def test_create_rejects_duplicate_failed_and_unknown(client, db):
    ac, _ = client
    agent, liked, _, failed = await _agent_with_runs(db)
    base = f"/api/v1/agents/{agent.id}/examples"

    assert (await ac.post(base, json={"run_id": liked.id})).status_code == 201
    r = await ac.post(base, json={"run_id": liked.id})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "EXAMPLE_EXISTS"
    r = await ac.post(base, json={"run_id": failed.id})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "RUN_NOT_SUCCESSFUL"
    r = await ac.post(base, json={"run_id": "nope"})
    assert r.status_code == 404 and r.json()["detail"]["code"] == "RUN_NOT_FOUND"


@pytest.mark.asyncio
async def test_suggestions_are_unused_thumbs_up_successes(client, db):
    ac, _ = client
    agent, liked, _, _ = await _agent_with_runs(db)
    base = f"/api/v1/agents/{agent.id}/examples"

    r = await ac.get(f"{base}/suggestions")
    assert [s["run_id"] for s in r.json()["data"]] == [liked.id]
    await ac.post(base, json={"run_id": liked.id})
    assert (await ac.get(f"{base}/suggestions")).json()["data"] == []


@pytest.mark.asyncio
async def test_other_users_cannot_touch_examples(client, db):
    ac, current = client
    agent, liked, _, _ = await _agent_with_runs(db)
    base = f"/api/v1/agents/{agent.id}/examples"
    ex = (await ac.post(base, json={"run_id": liked.id})).json()["data"]

    current["user"] = _user(OTHER_ID)
    assert (await ac.get(base)).status_code == 404
    assert (await ac.delete(f"{base}/{ex['id']}")).status_code == 404
