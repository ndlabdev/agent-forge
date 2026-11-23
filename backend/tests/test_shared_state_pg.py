"""Notes shared by the agents of a delegation tree (tools/shared_state.py), on
real Postgres: versions, writers racing for one key, the per-tree limit, and
one tree never seeing another's notes. Skipped unless TEST_PG_URL."""

from __future__ import annotations

import asyncio
import uuid

import pytest
import pytest_asyncio
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from tests.test_fan_out_pg import PG_URL, migrated  # noqa: F401 — fixture

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


@pytest_asyncio.fixture()
async def trees(migrated, monkeypatch):  # noqa: F811
    """Two root runs (two trees) and a tool factory for an agent in one of them."""
    from app.core import database
    from app.models.agent import Agent
    from app.models.run import Run
    from app.models.user import User
    from app.tools.shared_state import ReadSharedStateTool, WriteSharedStateTool

    engine = create_async_engine(PG_URL, pool_size=20)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(database, "AsyncSessionFactory", factory)
    async with factory() as db:
        user = User(email=f"{uuid.uuid4().hex[:10]}@notes.test", name="u", tier="pro", credits=10)
        db.add(user)
        await db.flush()
        agent = Agent(user_id=user.id, name="a", system_prompt="s")
        db.add(agent)
        await db.flush()
        roots = [Run(agent_id=agent.id, user_id=user.id, task="t") for _ in range(2)]
        db.add_all(roots)
        await db.commit()

    def tools(root: int, name: str):
        out = []
        for cls in (ReadSharedStateTool, WriteSharedStateTool):
            t = cls()
            t.set_run_context(roots[root].id, user.id)
            t.set_tree_context(root_run_id=roots[root].id, agent_name=name)
            out.append(t)
        return out
    try:
        yield tools
    finally:
        async with factory() as db:
            await db.execute(delete(User).where(User.id == user.id))
            await db.commit()
        await engine.dispose()


async def test_a_note_is_written_read_and_versioned(trees):
    read, write = trees(0, "Researcher")
    assert (await write.execute(key="market.vn", value="12M users")).content == "Wrote 'market.vn' (version 1)."
    assert (await write.execute(key="market.vn", value="13M users")).content == "Wrote 'market.vn' (version 2)."
    one = (await read.execute(key="market.vn")).content
    assert one == "[market.vn] version 2, by Researcher:\n13M users"
    assert "No shared note 'nope' yet." == (await read.execute(key="nope")).content


async def test_a_write_from_a_stale_read_is_refused(trees):
    _r, alice = trees(0, "Alice")
    _r, bob = trees(0, "Bob")
    await alice.execute(key="plan", value="A")                         # v1
    await bob.execute(key="plan", value="B", expected_version=1)      # v2
    stale = await alice.execute(key="plan", value="A2", expected_version=1)
    assert stale.is_error and "version 2 (by Bob)" in stale.content


async def test_writers_racing_to_create_one_key_leave_exactly_one_winner(trees):
    writers = [trees(0, f"agent{i}")[1] for i in range(6)]
    results = await asyncio.gather(*(w.execute(key="owner", value=f"agent{i}", expected_version=0)
                                     for i, w in enumerate(writers)))
    assert sum(not r.is_error for r in results) == 1
    read = trees(0, "x")[0]
    assert "version 1" in (await read.execute(key="owner")).content


async def test_one_tree_never_sees_anothers_notes_and_the_limit_holds(trees, monkeypatch):
    from app.tools import shared_state
    monkeypatch.setattr(shared_state, "MAX_KEYS_PER_TREE", 3)
    _r, w0 = trees(0, "a")
    r1, w1 = trees(1, "b")
    for k in ("k1", "k2", "k3"):
        assert not (await w0.execute(key=k, value="v")).is_error
    assert "At most 3 shared notes" in (await w0.execute(key="k4", value="v")).content
    assert not (await w0.execute(key="k1", value="again")).is_error  # replacing doesn't count
    assert (await r1.execute()).content == "No shared notes yet."
    assert not (await w1.execute(key="k1", value="tree 1's own")).is_error
    assert (await w0.execute(key="bad key!", value="v")).is_error


async def test_writers_racing_to_update_from_the_same_version_lose_no_update(trees, monkeypatch):
    """Six agents read version 1 and write back at once: one applies, five are
    told it changed — none is lost silently (no two "version 2"). Each writer
    waits after reading until the others have read too (or 0.3 s): without the
    tree's lock all six would read version 1 before any writes."""
    from app.tools import shared_state
    _r, first = trees(0, "first")
    await first.execute(key="draft", value="v1")
    real, arrived, everyone = shared_state._current, [], asyncio.Event()

    async def read_then_wait(db, tree_id, key):
        row = await real(db, tree_id, key)
        arrived.append(1)
        if len(arrived) == 6:
            everyone.set()
        try:
            await asyncio.wait_for(everyone.wait(), 0.3)
        except TimeoutError:
            pass
        return row
    monkeypatch.setattr(shared_state, "_current", read_then_wait)
    writers = [trees(0, f"agent{i}")[1] for i in range(6)]
    results = await asyncio.gather(*(w.execute(key="draft", value=f"by agent{i}", expected_version=1)
                                     for i, w in enumerate(writers)))
    assert sum(not r.is_error for r in results) == 1
    assert all("is at version 2" in r.content for r in results if r.is_error)
