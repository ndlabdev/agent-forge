"""MCP MC4 — who uses a server and how its tools do; deleting a server agents
use; plans and limits by space; the directory; a run that couldn't use a tool
says so (docs/MCP_SERVERS_PLAN.md §7.6–7.7), on real Postgres. Skipped
unless TEST_PG_URL."""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from sqlalchemy import select, update

from tests.mcp_servers import legacy_session_server, serve
from tests.test_mcp_servers_pg import _add, setup  # noqa: F401 — fixtures
from tests.test_mcp_trust_pg import _on, _tools
from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


@pytest.fixture()
def remote():
    with serve(legacy_session_server()) as base:
        yield {"url": f"{base}/mcp"}


async def _server(w: World, remote: dict, who: int = 0, name: str = "Desk", **body: Any) -> tuple[str, dict]:
    r = await _add(w, who, name, remote["url"], **body)
    assert r.status_code == 201, r.text
    sid = r.json()["data"]["id"]
    await w.client.post(f"/api/v1/mcp-servers/{sid}/discover")
    tools = await _tools(w, sid)
    for t in tools.values():
        await _on(w, sid, t)
    return sid, await _tools(w, sid)


async def _agent(w: World, owner: int, tools: list[str], org_id: str | None = None, name: str = "Agent",
                 approval: list[str] | None = None) -> str:
    from app.models.agent import Agent
    aid = await w.agent(owner, org_id)
    async with w.factory() as db:
        await db.execute(update(Agent).where(Agent.id == aid).values(
            tools=tools, name=name,
            approval_config={"enabled": True, "tools": approval, "timeout_seconds": 3600} if approval else None))
        await db.commit()
    return aid


async def _run_with(w: World, aid: str, who: int, calls: list[tuple[str, bool, int]], days_ago: int = 0) -> None:
    from app.models.run import Run
    async with w.factory() as db:
        run = Run(agent_id=aid, user_id=w.users[who].id, task="t", status="success",
                  steps=[{"step": 1, "tool_calls": [{"id": n, "name": n, "is_error": e, "duration_ms": d,
                                                     "started_at": int(time.time() * 1000)} for n, e, d in calls]}])
        db.add(run)
        await db.flush()
        if days_ago:
            await db.execute(update(Run).where(Run.id == run.id).values(
                created_at=datetime.now(timezone.utc) - timedelta(days=days_ago)))
        await db.commit()


async def test_usage_names_the_agents_and_counts_calls_errors_and_time(w, remote):
    sid, tools = await _server(w, remote)
    add, fail = tools["add"]["call_name"], tools["fail"]["call_name"]
    a1 = await _agent(w, 0, [add, "calculator"], name="Adder", approval=[add])
    a2 = await _agent(w, 0, [add, fail], name="Both")
    await _agent(w, 0, ["calculator"], name="Neither")
    await _agent(w, 1, [add], name="Someone else's")  # another person's: never this server's
    await _run_with(w, a1, 0, [(add, False, 100), (add, False, 300), ("calculator", False, 5)])
    await _run_with(w, a2, 0, [(fail, True, 50)])
    await _run_with(w, a2, 0, [(add, False, 9999)], days_ago=40)  # outside the 30 days
    w.as_user(0)
    u = (await w.client.get(f"/api/v1/mcp-servers/{sid}/usage")).json()["data"]
    assert {a["name"]: (a["tools"], a["asks_before"]) for a in u["agents"]} == {
        "Adder": (["add"], ["add"]), "Both": (["add", "fail"], [])}
    assert u["others"] == 0 and u["days"] == 30
    by = {t["name"]: t for t in u["tools"]}
    assert (by["add"]["used_by"], by["add"]["calls"], by["add"]["errors"], by["add"]["median_ms"]) == (2, 2, 0, 200)
    assert (by["fail"]["calls"], by["fail"]["errors"]) == (1, 1)
    assert (by["headers"]["used_by"], by["headers"]["calls"], by["headers"]["median_ms"]) == (0, 0, None)
    card = next(x for x in (await w.client.get("/api/v1/mcp-servers")).json()["data"] if x["id"] == sid)
    assert card["used_by"] == 2
    assert (await w.client.get(f"/api/v1/mcp-servers/{sid}")).json()["data"]["used_by"] == 2


async def test_a_server_counts_only_the_agents_that_have_its_own_tools(w, remote):
    # Another server's tools in an agent don't make this one "used" (the count
    # once read every server's tools).
    sid, tools = await _server(w, remote)
    other, _ = await _server(w, remote, name="Other desk")
    await _agent(w, 0, [tools["add"]["call_name"]], name="Uses the first")
    w.as_user(0)
    cards = {c["id"]: c for c in (await w.client.get("/api/v1/mcp-servers")).json()["data"]}
    assert (cards[sid]["used_by"], cards[other]["used_by"]) == (1, 0)


async def test_a_member_sees_only_the_organizations_agents_they_may_use(w, remote):
    org = await w.org(0, [1])
    sid, tools = await _server(w, remote, 0, org_server=True)
    add = tools["add"]["call_name"]
    shared = await _agent(w, 0, [add], org, name="Shared")
    await _agent(w, 0, [add], org, name="Private")
    await w.assign(org, shared, 1)
    w.as_user(1)
    u = (await w.client.get(f"/api/v1/mcp-servers/{sid}/usage")).json()["data"]
    assert [a["name"] for a in u["agents"]] == ["Shared"] and u["others"] == 1


async def test_deleting_a_server_agents_use_is_refused_unless_its_tools_come_out(w, remote):
    from app.models.agent import Agent
    from app.models.agent_version import AgentVersion
    from app.models.mcp_server import McpServer
    from app.models.notification import Notification
    org = await w.org(0, [1])
    sid, tools = await _server(w, remote, 0, org_server=True)
    add, fail = tools["add"]["call_name"], tools["fail"]["call_name"]
    aid = await _agent(w, 1, [add, fail, "calculator"], org, name="Mine", approval=[add, "calculator"])
    w.as_user(0)
    r = await w.client.delete(f"/api/v1/mcp-servers/{sid}")
    assert r.status_code == 409
    d = r.json()["detail"]
    assert (d["code"], d["agents"], d["names"]) == ("MCP_SERVER_IN_USE", 1, ["Mine"])
    async with w.factory() as db:
        assert (await db.get(McpServer, sid)).is_active is True
    r = await w.client.delete(f"/api/v1/mcp-servers/{sid}", params={"detach": "true"})
    assert r.status_code == 204, r.text
    async with w.factory() as db:
        agent = await db.get(Agent, aid)
        assert agent.tools == ["calculator"]
        assert agent.approval_config["tools"] == ["calculator"] and agent.approval_config["enabled"] is True
        versions = (await db.execute(select(AgentVersion.tools).where(AgentVersion.agent_id == aid))).scalars().all()
        assert [add, fail, "calculator"] in versions  # what it was, in its History
        assert (await db.get(McpServer, sid)).is_active is False
        notes = (await db.execute(select(Notification.user_id, Notification.event).where(
            Notification.event == "mcp_tools_removed"))).all()
    assert notes == [(w.users[1].id, "mcp_tools_removed")]  # its maker, not who deleted it


async def test_deleting_an_unused_server_needs_nothing_more(w, remote):
    sid, _ = await _server(w, remote)
    await _agent(w, 1, ["calculator"])
    w.as_user(0)
    assert (await w.client.delete(f"/api/v1/mcp-servers/{sid}")).status_code == 204


async def test_plans_and_limits_are_the_spaces(w, remote, monkeypatch):
    from app.api.v1 import mcp_servers as api
    from app.models.organization import Organization
    from app.models.user import User
    monkeypatch.setitem(api.MCP_SERVER_LIMITS, "pro", 2)
    org = await w.org(0, [1], tier="pro")
    await _add(w, 0, "P1", remote["url"])
    await _add(w, 0, "O1", remote["url"], org_server=True)
    await _add(w, 0, "O2", remote["url"], org_server=True)
    # the organization's two don't count against the person's own
    assert (await _add(w, 0, "P2", remote["url"])).status_code == 201
    full = await _add(w, 0, "O3", remote["url"], org_server=True)
    assert full.status_code == 403 and full.json()["detail"]["code"] == "LIMIT_REACHED"
    assert "organization" in full.json()["detail"]["message"]
    # a Free organization: no MCP servers of its own, whatever its admin's plan
    async with w.factory() as db:
        await db.execute(update(Organization).where(Organization.id == org).values(tier="free"))
        await db.commit()
    free_org = await _add(w, 0, "O4", remote["url"], org_server=True)
    assert free_org.status_code == 403 and free_org.json()["detail"]["code"] == "PLAN_REQUIRED"
    # a Free person who is an admin of a Pro organization adds the organization's
    async with w.factory() as db:
        await db.execute(update(Organization).where(Organization.id == org).values(tier="business"))
        await db.execute(update(User).where(User.id == w.users[0].id).values(tier="free"))
        await db.commit()
    w.users[0].tier = "free"
    assert (await _add(w, 0, "Mine", remote["url"])).json()["detail"]["code"] == "PLAN_REQUIRED"
    assert (await _add(w, 0, "O5", remote["url"], org_server=True)).status_code == 201
    w.as_user(0)
    assert (await w.client.post("/api/v1/mcp-servers/probe", json={"url": remote["url"]})).status_code == 200


async def test_the_directory_lists_checked_servers_only(w):
    from app.tools.mcp.directory import entries
    r = (await w.client.get("/api/v1/mcp-servers/directory")).json()["data"]
    assert [{k: v for k, v in e.items() if k != "available"} for e in r] == entries() and len(r) >= 5
    # One whose server takes only hand-made clients is listed as not set up until Heedpilot has its own.
    assert {e["key"]: e["available"] for e in r}["hubspot"] is False
    assert all(e["url"].startswith("https://") and e["docs"].startswith("https://") for e in r)
    assert all(e["checked"] in ("connected", "sign_in_found") and e["checked_on"] for e in r)
    assert all(e["auth"] == "oauth" for e in r if e["checked"] == "sign_in_found")
    assert len({e["key"] for e in r}) == len(r)


async def test_a_failing_call_is_an_error_in_the_run_record(w, remote):
    from app.core.org_scope import Scope
    from app.tools.registry import get_tools_async
    sid, tools = await _server(w, remote)
    loaded = {t.name: t for t in await get_tools_async(
        [tools["add"]["call_name"], tools["fail"]["call_name"]], Scope(w.users[0].id, None))}
    ok = await loaded[tools["add"]["call_name"]].execute(a=1, b=2)
    bad = await loaded[tools["fail"]["call_name"]].execute()
    assert (ok.is_error, bad.is_error) == (False, True)
    assert bad.content.startswith("MCP tool error:")


async def test_a_run_says_which_of_its_tools_it_couldnt_use(w, remote, monkeypatch):
    from app.config import get_settings
    from app.core.providers.fake_adapter import FakeAdapter
    from app.models.agent import Agent
    from app.models.run import Run
    from app.workers import tasks
    sid, tools = await _server(w, remote)
    add, fail = tools["add"]["call_name"], tools["fail"]["call_name"]
    await w.client.patch(f"/api/v1/mcp-servers/{sid}/tools/{tools['fail']['id']}", json={"is_enabled": False})
    async with w.factory() as db:
        agent = Agent(user_id=w.users[0].id, name="a", system_prompt="s", model_preference="loadtest-fake",
                      tools=[add, fail, "mcp_zzzzzz_gone"])
        db.add(agent)
        await db.commit()
        run = Run(agent_id=agent.id, user_id=w.users[0].id, task="go", origin="schedule")
        db.add(run)
        await db.commit()
    seen: list[list[str]] = []
    original = FakeAdapter.call

    async def call(self: Any, model: str, system_prompt: str, messages: list, tools: Any = None, **kw: Any):
        seen.append(sorted(t.name for t in tools or []))
        return await original(self, model, system_prompt, messages, tools, **kw)
    settings = get_settings()
    monkeypatch.setattr(settings, "FAKE_LLM_ENABLED", True)
    monkeypatch.setattr(settings, "FAKE_LLM_LATENCY_MS", 0)
    monkeypatch.setattr(settings, "OTEL_EXPORTER_OTLP_ENDPOINT", "")
    monkeypatch.setattr(FakeAdapter, "call", call)

    async def publish(*_a: Any) -> None:
        return None
    monkeypatch.setattr(tasks.infra, "_publish", publish)
    monkeypatch.setattr(tasks.store_run_memory_task, "delay", lambda *_a: None)
    monkeypatch.setattr(tasks.export_run_trace_task, "delay", lambda *_a: None)
    await tasks.agent_run._execute_inner(run.id, object())
    assert seen and seen[0] == [add]
    async with w.factory() as db:
        done = await db.get(Run, run.id)
    assert done.missing_tools == [fail, "mcp_zzzzzz_gone"]
    w.as_user(0)
    assert (await w.client.get(f"/api/v1/runs/{run.id}")).json()["data"]["missing_tools"] == [fail, "mcp_zzzzzz_gone"]
