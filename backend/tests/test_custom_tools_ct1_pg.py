"""Custom Tools CT1 — in agents and over their life (docs/CUSTOM_TOOLS_PLAN.md):
what a tool's method says it does; tools that change things ask before
running (Q2), by the agent's own space; who uses a tool and how it does;
deleting one agents use (Q6); why an agent's tool is unavailable. On real
Postgres. Skipped unless TEST_PG_URL."""

from __future__ import annotations

import time
from typing import Any

import pytest
from sqlalchemy import select, update

from tests.test_custom_tools_ct0_pg import _create, _tool, setup  # noqa: F401 — fixtures
from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]

URL = "https://example.com/api"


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


async def test_its_method_says_what_it_does_and_whether_it_asks(w, setup):
    for name, method in (("read_it", "GET"), ("make_it", "POST"), ("drop_it", "DELETE")):
        assert (await _create(w, 0, _tool(name, URL, http_method=method))).status_code == 201
    quiet = await _create(w, 0, _tool("quiet_post", URL, http_method="POST", ask_before=False))
    assert quiet.json()["data"]["ask_before"] is False
    listed = {t["name"]: t for t in (await w.client.get("/api/v1/custom-tools")).json()["data"]}
    assert {n: (t["risk"], t["ask_before"]) for n, t in listed.items()} == {
        "read_it": ("read_only", False), "make_it": ("writes", True), "drop_it": ("destructive", True),
        "quiet_post": ("writes", False)}
    picker = {t["name"]: t for t in (await w.client.get("/api/v1/tools")).json()["data"] if t.get("is_custom")}
    assert (picker["make_it"]["acts_outside"], picker["make_it"]["risk"], picker["make_it"]["asks_before"]) == (
        True, "writes", True)
    assert (picker["read_it"]["acts_outside"], picker["read_it"]["asks_before"]) == (True, False)


async def test_tools_that_change_things_ask_once_added_to_an_agent(w, setup):
    from app.models.agent import Agent
    from app.models.audit_log import AuditLog
    await _create(w, 0, _tool("read_it", URL))
    make = (await _create(w, 0, _tool("make_it", URL, http_method="POST"))).json()["data"]
    w.as_user(0)
    r = await w.client.post("/api/v1/agents", json={"name": "Maker", "system_prompt": "s", "tools": ["read_it", "make_it"]})
    assert r.status_code == 201, r.text
    async with w.factory() as db:
        agent = await db.get(Agent, r.json()["data"]["id"])
    assert agent.approval_config["tools"] == ["make_it"]
    # on a later save, only what was added
    aid = await _agent(w, 0, ["read_it"])
    await w.client.put(f"/api/v1/agents/{aid}", json={"tools": ["read_it", "make_it"]})
    async with w.factory() as db:
        assert (await db.get(Agent, aid)).approval_config["tools"] == ["make_it"]
    # its managers can let it run without asking — audited
    await w.client.put(f"/api/v1/custom-tools/{make['id']}", json={"ask_before": False})
    async with w.factory() as db:
        audits = (await db.execute(select(AuditLog.action).where(
            AuditLog.action == "custom_tool.runs_without_asking"))).scalars().all()
    assert audits == ["custom_tool.runs_without_asking"]
    aid2 = await _agent(w, 0, [])
    await w.client.put(f"/api/v1/agents/{aid2}", json={"tools": ["make_it"]})
    async with w.factory() as db:
        assert (await db.get(Agent, aid2)).approval_config is None


async def test_asking_is_decided_by_the_agents_own_space(w, setup):
    """A personal tool and an organization's of one name: each agent goes by its own space's."""
    from app.models.agent import Agent
    org = await w.org(0, [1])
    await _create(w, 0, _tool("sync", URL, http_method="POST", ask_before=False))  # personal: quiet
    await _create(w, 0, {**_tool("sync", URL, http_method="POST"), "org_tool": True})  # org's: asks
    personal = await _agent(w, 0, [])
    in_org = await _agent(w, 0, [], org)
    w.as_user(0)
    await w.client.put(f"/api/v1/agents/{personal}", json={"tools": ["sync"]})
    await w.client.put(f"/api/v1/agents/{in_org}", json={"tools": ["sync"]})
    async with w.factory() as db:
        assert (await db.get(Agent, personal)).approval_config is None
        assert (await db.get(Agent, in_org)).approval_config["tools"] == ["sync"]


async def test_usage_names_the_agents_and_counts_calls(w, setup):
    from app.models.run import Run
    tid = (await _create(w, 0, _tool("lookup", URL))).json()["data"]["id"]
    a1 = await _agent(w, 0, ["lookup", "calculator"], name="Uses it", approval=["lookup"])
    await _agent(w, 0, ["calculator"], name="Doesn't")
    await _agent(w, 1, ["lookup"], name="Someone else's")  # another space: not this tool
    async with w.factory() as db:
        db.add(Run(agent_id=a1, user_id=w.users[0].id, task="t", status="success", steps=[{"tool_calls": [
            {"name": "lookup", "is_error": False, "duration_ms": 100, "started_at": int(time.time() * 1000)},
            {"name": "lookup", "is_error": True, "duration_ms": 300, "started_at": int(time.time() * 1000)}]}]))
        await db.commit()
    w.as_user(0)
    u = (await w.client.get(f"/api/v1/custom-tools/{tid}/usage")).json()["data"]
    assert ([(a["name"], a["asks_before"]) for a in u["agents"]], u["others"]) == ([("Uses it", True)], 0)
    assert (u["calls"], u["errors"], u["median_ms"], u["days"]) == (2, 1, 200, 30)
    listed = next(t for t in (await w.client.get("/api/v1/custom-tools")).json()["data"] if t["id"] == tid)
    assert listed["used_by"] == 1
    assert (await w.client.get(f"/api/v1/custom-tools/{tid}")).json()["data"]["used_by"] == 1


async def test_deleting_a_tool_agents_use_is_refused_unless_it_comes_out(w, setup):
    from app.models.agent import Agent
    from app.models.agent_version import AgentVersion
    from app.models.custom_tool import CustomTool
    from app.models.notification import Notification
    org = await w.org(0, [1])
    tid = (await _create(w, 0, {**_tool("shared", URL, http_method="POST"), "org_tool": True})).json()["data"]["id"]
    aid = await _agent(w, 1, ["shared", "calculator"], org, name="Member's", approval=["shared", "calculator"])
    w.as_user(0)
    r = await w.client.delete(f"/api/v1/custom-tools/{tid}")
    assert r.status_code == 409
    assert (r.json()["detail"]["code"], r.json()["detail"]["agents"], r.json()["detail"]["names"]) == (
        "CUSTOM_TOOL_IN_USE", 1, ["Member's"])
    async with w.factory() as db:
        assert (await db.get(CustomTool, tid)).is_active is True
    assert (await w.client.delete(f"/api/v1/custom-tools/{tid}", params={"detach": "true"})).status_code == 204
    async with w.factory() as db:
        agent = await db.get(Agent, aid)
        assert agent.tools == ["calculator"] and agent.approval_config["tools"] == ["calculator"]
        assert ["shared", "calculator"] in (await db.execute(select(AgentVersion.tools).where(
            AgentVersion.agent_id == aid))).scalars().all()
        notes = (await db.execute(select(Notification.user_id).where(Notification.event == "custom_tool_removed"))).scalars().all()
    assert notes == [w.users[1].id]
    unused = (await _create(w, 0, _tool("unused", URL))).json()["data"]["id"]
    assert (await w.client.delete(f"/api/v1/custom-tools/{unused}")).status_code == 204


async def test_why_an_agents_tool_is_unavailable(w, setup):
    tid = (await _create(w, 0, _tool("gone_soon", URL))).json()["data"]["id"]
    await _create(w, 0, _tool("still_here", URL))
    await _create(w, 1, _tool("theirs", URL))
    w.as_user(0)
    await w.client.delete(f"/api/v1/custom-tools/{tid}")

    async def status(names: list[str]) -> dict[str, Any]:
        r = await w.client.get("/api/v1/tools/status", params={"names": names})
        assert r.status_code == 200, r.text
        return {x["name"]: (x["source"], x["reason"], x["tool"]) for x in r.json()["data"]}
    got = await status(["gone_soon", "still_here", "theirs", "nothing", "mcp_zzzzzz_x"])
    assert got == {"gone_soon": ("custom", "deleted", "Gone_Soon"), "still_here": ("custom", "ok", "Still_Here"),
                   "theirs": ("custom", "unknown", None), "nothing": ("custom", "unknown", None),
                   "mcp_zzzzzz_x": ("mcp", "unknown", None)}
    # a name given again after a deletion counts as there
    await _create(w, 0, _tool("gone_soon", URL))
    assert (await status(["gone_soon"]))["gone_soon"][1] == "ok"


async def test_a_member_sees_only_the_organizations_agents_they_may_use(w, setup):
    org = await w.org(0, [1])
    tid = (await _create(w, 0, {**_tool("org_lookup", URL), "org_tool": True})).json()["data"]["id"]
    shared = await _agent(w, 0, ["org_lookup"], org, name="Shared")
    await _agent(w, 0, ["org_lookup"], org, name="Private")
    await w.assign(org, shared, 1)
    w.as_user(1)
    u = (await w.client.get(f"/api/v1/custom-tools/{tid}/usage")).json()["data"]
    assert [a["name"] for a in u["agents"]] == ["Shared"] and u["others"] == 1
