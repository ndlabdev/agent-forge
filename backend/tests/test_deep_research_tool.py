"""deep_research tool: child research run, source hand-off into the caller's
citation registry, per-tree limits, failures; engine wiring and deadline.
SQLite in memory; the child run's execution is faked."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from sqlalchemy import JSON, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.citations import SourceRegistry
from app.core.database import Base

engine = create_async_engine("sqlite+aiosqlite:///:memory:")
Session = async_sessionmaker(engine, expire_on_commit=False)

REPORT = """# EV market report

## Summary

- VinFast leads [S1, S2]. Prices start at 269m VND [S2].

Confidence: moderate.

## Details

Long section [S1]

## Sources

- **[S1]** [Page one](https://one.example/a)
"""
SOURCES = [
    {"id": "S1", "title": "Page one", "url": "https://one.example/a", "snippet": "VinFast 35.5%"},
    {"id": "S2", "title": "handbook.md", "url": None, "kb_id": "kb1", "doc_id": "d1", "snippet": "269m"},
]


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
async def ctx(monkeypatch) -> AsyncGenerator[SimpleNamespace, None]:
    import app.core.database as database
    from app.models.agent import Agent
    from app.models.run import Run
    from app.models.user import User
    from app.workers import tasks

    monkeypatch.setattr(database, "AsyncSessionFactory", Session)
    async with Session() as db:
        user = User(email=f"{uuid.uuid4().hex[:8]}@t.test", name="u", tier="pro", credits=50)
        db.add(user)
        await db.flush()
        agent = Agent(user_id=user.id, name="A", system_prompt="s", tools=["deep_research"])
        db.add(agent)
        await db.flush()
        parent = Run(agent_id=agent.id, user_id=user.id, task="parent task")
        db.add(parent)
        await db.commit()

    outcome = {"status": "success", "result": REPORT, "sources": SOURCES, "credits": 5}
    executed: list[str] = []

    async def fake_execute(run_id, *a, **k):
        executed.append(run_id)
        async with Session() as db:
            child = await db.get(Run, run_id)
            child.status = outcome["status"]
            child.result = outcome["result"] if outcome["status"] == "success" else None
            child.error_message = None if outcome["status"] == "success" else "No usable sources were found: x"
            child.sources = outcome["sources"]
            child.credits_used = outcome["credits"]
            await db.commit()

    monkeypatch.setattr(tasks, "_execute", fake_execute)

    from app.tools.deep_research import DeepResearchTool
    registry = SourceRegistry()
    registry.add_web("https://already.example", "Earlier source", "x")  # caller already has S1
    events: list[tuple[str, dict]] = []

    async def emit(e, d):
        events.append((e, d))

    tool = DeepResearchTool()
    tool.set_run_context(parent.id, user.id)
    tool.set_research_context(agent_id=agent.id, root_run_id=None, depth=0, registry=registry, emit=emit)
    yield SimpleNamespace(tool=tool, registry=registry, parent=parent, agent=agent, user=user,
                          outcome=outcome, executed=executed, events=events)


@pytest.mark.asyncio
async def test_child_research_run_and_sources_join_callers_registry(ctx):
    from app.models.run import Run
    result = await ctx.tool.execute(question="  EV market in   Vietnam 2026 ", depth="standard")
    assert not result.is_error, result.content

    async with Session() as db:
        child = (await db.execute(select(Run).where(Run.id == ctx.executed[0]))).scalar_one()
    assert child.mode == "research" and child.research == {"depth": "standard", "include_kb": True}
    assert child.task == "EV market in Vietnam 2026"
    assert (child.parent_run_id, child.root_run_id, child.depth) == (ctx.parent.id, ctx.parent.id, 1)

    # caller's S1 was taken: the child's S1 / S2 become S2 / S3 here
    assert "- VinFast leads [S2, S3]. Prices start at 269m VND [S3]." in result.content
    assert "Long section" not in result.content  # only the summary, not the whole report
    assert "- [S2] Page one — https://one.example/a" in result.content and "- [S3] handbook.md" in result.content
    s2, s3 = ctx.registry.get("S2"), ctx.registry.get("S3")
    assert s2.url == "https://one.example/a"
    assert s3.url is None and s3.kb_id == "kb1"  # knowledge-base source, not a link
    assert result.metadata["child_run_id"] == child.id
    assert [e for e, _ in ctx.events] == ["child_run_start", "child_run_done"]


@pytest.mark.asyncio
async def test_two_research_runs_per_tree(ctx):
    for _ in range(2):
        assert not (await ctx.tool.execute(question="q")).is_error
    third = await ctx.tool.execute(question="q")
    assert third.is_error and "limit reached (2 per task)" in third.content
    assert len(ctx.executed) == 2


@pytest.mark.asyncio
async def test_failed_research_is_reported_not_raised(ctx):
    ctx.outcome["status"] = "error"
    result = await ctx.tool.execute(question="xkqwz")
    assert result.is_error and "did not complete (error)" in result.content
    assert "No usable sources" in result.content
    assert len(ctx.registry) == 1  # nothing registered


@pytest.mark.asyncio
async def test_guards(ctx):
    from app.tools.deep_research import DeepResearchTool
    assert (await ctx.tool.execute(question="  ")).is_error
    deep_child = DeepResearchTool()
    deep_child.set_run_context("r", "u")
    deep_child.set_research_context(agent_id="a", root_run_id="root", depth=2, registry=SourceRegistry())
    out = await deep_child.execute(question="q")
    assert out.is_error and "this deep" in out.content and ctx.executed == []
    bogus = await ctx.tool.execute(question="q", depth="ultra")
    assert not bogus.is_error  # unknown depth → quick


def test_timeout_covers_a_whole_research_run():
    from app.config import get_settings
    from app.tools.deep_research import DeepResearchTool
    assert DeepResearchTool().timeout_seconds > get_settings().RESEARCH_MAX_SECONDS + 180


# ── engine wiring ────────────────────────────────────────────

from tests import test_resumable_approvals as _ra  # noqa: E402

harness = _ra.harness  # re-exported so pytest registers the fixture here


@pytest.mark.asyncio
async def test_engine_gives_the_tool_its_context_and_a_longer_deadline(harness, monkeypatch):
    from app.core import engine as engine_mod
    tools, script, _ = harness

    class FakeResearch(_ra._CountingTool):
        def __init__(self):
            super().__init__("deep_research")
            self.context = None

        def set_research_context(self, **kw):
            self.context = kw
    research_tool = FakeResearch()
    tools["deep_research"] = research_tool

    timeouts: list[float] = []
    real_wait_for = engine_mod.asyncio.wait_for

    async def spy_wait_for(coro, timeout):
        timeouts.append(timeout)
        return await real_wait_for(coro, timeout)
    monkeypatch.setattr(engine_mod.asyncio, "wait_for", spy_wait_for)

    agent = _ra._agent(approval_tools=())
    agent.tools = ["safe", "deep_research"]
    agent.approval_config = None
    script.append(_ra._final("done"))
    await _ra._start(agent, _ra._run())

    assert research_tool.context["agent_id"] == "agent-1" and research_tool.context["depth"] == 0
    assert isinstance(research_tool.context["registry"], SourceRegistry)
    from app.config import get_settings
    assert timeouts[-1] >= engine_mod.TIMEOUT_SECONDS + get_settings().RESEARCH_MAX_SECONDS


# ── main LLM call retries (a research child can exhaust the quota) ──


@pytest.mark.asyncio
async def test_main_llm_call_retries_transient_errors_before_streaming(monkeypatch):
    from app.core import engine as engine_mod, llm_router

    class RateLimited(Exception):
        status_code = 429

    calls = {"n": 0}

    async def flaky(**kw):
        calls["n"] += 1
        if calls["n"] < 3:
            raise RateLimited()
        return "ok"

    sleeps: list[float] = []

    async def no_sleep(s):
        sleeps.append(s)
    monkeypatch.setattr(llm_router, "call_llm", flaky)
    monkeypatch.setattr(engine_mod.asyncio, "sleep", no_sleep)
    out = await engine_mod._call_with_streaming(model="m", system_prompt="s", messages=[], tools=None,
                                                api_key=None, emit=None, step_num=1)
    assert out == "ok" and calls["n"] == 3 and sleeps == [5, 15]

    class Fatal(Exception):
        status_code = 400

    async def fatal(**kw):
        raise Fatal()
    monkeypatch.setattr(llm_router, "call_llm", fatal)
    with pytest.raises(Fatal):
        await engine_mod._call_with_streaming(model="m", system_prompt="s", messages=[], tools=None,
                                              api_key=None, emit=None, step_num=1)


@pytest.mark.asyncio
async def test_no_retry_once_text_was_streamed(monkeypatch):
    from app.core import engine as engine_mod, llm_router

    class RateLimited(Exception):
        status_code = 429

    attempts = {"n": 0}

    async def stream(**kw):
        attempts["n"] += 1
        yield SimpleNamespace(type="text_delta", text="partial ")
        raise RateLimited()
    monkeypatch.setattr(llm_router, "stream_llm", stream)

    async def emit(e, d):
        pass
    with pytest.raises(RateLimited):
        await engine_mod._call_with_streaming(model="m", system_prompt="s", messages=[], tools=None,
                                              api_key=None, emit=emit, step_num=1)
    assert attempts["n"] == 1
