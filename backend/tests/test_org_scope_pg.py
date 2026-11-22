"""Organization O0 (docs/ORG_PLAN.md): whose resources are whose, and what a
run may use — on real Postgres. Each test is one finding (F9–F16) that used to
reproduce. Skipped unless TEST_PG_URL is set."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from sqlalchemy import select, update

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


@pytest.fixture(autouse=True)
def test_db_everywhere(w, monkeypatch):
    """Code that opens its own session (the tool registry, the executors) uses the test database."""
    from app.core import database
    monkeypatch.setattr(database, "AsyncSessionFactory", w.factory)


@pytest.fixture()
def open_limits(w):
    """The rate limiters need Redis."""
    from app.core import rate_limit
    app = w.client._transport.app
    for name in dir(rate_limit):
        if name.endswith("_rate_limit"):
            app.dependency_overrides[getattr(rate_limit, name)] = lambda: None


async def _role(w: World, org: str, user: int, role: str) -> None:
    from app.models.org_member import OrgMember
    async with w.factory() as db:
        await db.execute(update(OrgMember).where(OrgMember.org_id == org, OrgMember.user_id == w.users[user].id)
                         .values(role=role))
        await db.commit()


async def _leave(w: World, user: int) -> None:
    w.as_user(user)
    assert (await w.client.post("/api/v1/orgs/leave")).status_code == 200


async def _secret(w: World, owner: int, name: str, value: str, org_id: str | None) -> str:
    from app.models.secret import Secret
    from app.utils.crypto import encrypt_api_key
    async with w.factory() as db:
        s = Secret(user_id=w.users[owner].id, org_id=org_id, name=name, encrypted_value=encrypt_api_key(value))
        db.add(s)
        await db.commit()
        return s.id


async def _tool(w: World, owner: int, name: str, org_id: str | None, url: str = "https://api.example.com/{{KEY}}") -> str:
    from app.models.custom_tool import CustomTool
    async with w.factory() as db:
        t = CustomTool(user_id=w.users[owner].id, org_id=org_id, name=name, display_name=name, description="d",
                       input_schema={"type": "object", "properties": {}}, http_method="GET", url_template=url,
                       headers_template={})
        db.add(t)
        await db.commit()
        return t.id


# ── F9 / F10: what a run may use is its agent's ─────────────


async def test_a_run_resolves_secrets_of_its_agents_scope_only(w):
    from app.tools.custom_tool_executor import CustomToolExecutor
    from app.models.custom_tool import CustomTool
    org = await w.org(0, [1])
    await _secret(w, 0, "KEY", "org-value", org)
    await _secret(w, 1, "KEY", "member-personal", None)
    tool_id = await _tool(w, 1, "mine", None)
    async with w.factory() as db:
        tool = await db.get(CustomTool, tool_id)
    ex = CustomToolExecutor.from_model(tool)

    # A personal agent's run (the member's, with the organization selected in
    # the app): their own secret — never the organization's.
    from app.tools.custom_tool_executor import CallError
    ex.set_run_context("r", w.users[1].id, None)
    assert await ex._secrets({"KEY"}) == {"KEY": "member-personal"}
    # An organization's agent's run: the organization's secret.
    ex.set_run_context("r", w.users[1].id, org)
    assert await ex._secrets({"KEY"}) == {"KEY": "org-value"}
    # Someone who isn't in the organization runs nothing of it: their own scope
    # only — and a secret it doesn't have stops the call (never sent blank).
    ex.set_run_context("r", w.users[2].id, None)
    with pytest.raises(CallError):
        await ex._secrets({"KEY"})
    # Even the one who added the organization's secret: their personal agent doesn't get it.
    ex.set_run_context("r", w.users[0].id, None)
    with pytest.raises(CallError):
        await ex._secrets({"KEY"})


async def test_the_browser_types_only_secrets_of_its_runs_scope(w):
    from app.tools.browser import BrowserTool
    org = await w.org(0, [1])
    await _secret(w, 0, "SITE_PASSWORD", "org-pass", org)
    await _secret(w, 0, "MY_PASSWORD", "my-pass", None)
    browser = BrowserTool()
    browser.set_run_context("r", w.users[0].id, None)
    assert set(await browser._load_secrets(None, values=False)) == {"MY_PASSWORD"}
    browser.set_run_context("r", w.users[0].id, org)
    assert set(await browser._load_secrets(None, values=False)) == {"SITE_PASSWORD"}


async def test_built_in_tools_read_saved_credentials_of_their_runs_scope_only(w):
    # Slack / GitHub / Sheets take their credential from Secrets, not from the
    # model (docs/CORE_CAPABILITIES_ANALYSIS.md C2) — the run's scope, as above.
    from app.tools.slack_notify import SlackNotifyTool
    org = await w.org(0, [1])
    await _secret(w, 0, "SLACK_WEBHOOK_URL", "https://hooks.slack.com/services/ORG", org)
    await _secret(w, 1, "SLACK_WEBHOOK_URL", "https://hooks.slack.com/services/MINE", None)
    tool = SlackNotifyTool()
    tool.set_run_context("r", w.users[1].id, None)
    assert await tool._saved_secret("SLACK_WEBHOOK_URL") == "https://hooks.slack.com/services/MINE"
    tool.set_run_context("r", w.users[1].id, org)
    assert await tool._saved_secret("SLACK_WEBHOOK_URL") == "https://hooks.slack.com/services/ORG"
    tool.set_run_context("r", w.users[2].id, None)
    assert await tool._saved_secret("SLACK_WEBHOOK_URL") is None
    tool.set_run_context("r", w.users[0].id, None)  # who added the org's secret, on a personal agent
    assert await tool._saved_secret("SLACK_WEBHOOK_URL") is None


async def test_the_tools_of_a_run_are_its_agents_whatever_is_selected_in_the_app(w):
    from app.core.org_scope import Scope
    from app.models.user import User
    from app.tools.registry import get_active_tool_names, get_tools_async
    org = await w.org(0, [1])
    await _tool(w, 0, "org_lookup", org)
    await _tool(w, 0, "my_lookup", None)
    # The owner has gone back to their personal account in the app.
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[0].id).values(active_org_id=None))
        await db.commit()
    org_run = await get_tools_async(["org_lookup", "my_lookup"], Scope(w.users[0].id, org))
    assert [t.name for t in org_run] == ["org_lookup"]  # the organization's agent: its tools only
    personal_run = await get_tools_async(["org_lookup", "my_lookup"], Scope(w.users[0].id, None))
    assert [t.name for t in personal_run] == ["my_lookup"]
    names = await get_active_tool_names(Scope(w.users[1].id, org))
    assert "org_lookup" in names and "my_lookup" not in names
    # MCP tools too.
    from app.models.mcp_server import McpServer, McpServerTool
    async with w.factory() as db:
        from app.tools.mcp.naming import call_name, new_handle
        names: dict[str, str] = {}
        for name, owner_org in (("orgsrv", org), ("mysrv", None)):
            handle = new_handle()
            server = McpServer(user_id=w.users[0].id, org_id=owner_org, name=name, handle=handle,
                               url="https://mcp.example.com/sse")
            db.add(server)
            await db.flush()
            names[name] = call_name(handle, "search")
            db.add(McpServerTool(server_id=server.id, name="search", call_name=names[name], is_enabled=True,
                                 state="approved"))
        await db.commit()
    org_names = await get_active_tool_names(Scope(w.users[0].id, org))
    my_names = await get_active_tool_names(Scope(w.users[0].id, None))
    assert names["orgsrv"] in org_names and names["mysrv"] not in org_names
    assert names["mysrv"] in my_names and names["orgsrv"] not in my_names


async def test_an_organizations_agent_running_unattended_has_its_tools(w, monkeypatch):
    """F9 end to end: the engine, a real run of the organization's agent, its
    owner on their personal account in the app — the organization's tool is
    offered to the model."""
    from app.config import get_settings
    from app.core.providers.fake_adapter import FakeAdapter
    from app.models.agent import Agent
    from app.models.run import Run
    from app.models.user import User
    from app.workers import tasks
    org = await w.org(0, [1])
    await _tool(w, 0, "org_lookup", org)
    async with w.factory() as db:
        agent = Agent(user_id=w.users[0].id, org_id=org, name="a", system_prompt="s",
                      model_preference="loadtest-fake", tools=["org_lookup"])
        db.add(agent)
        await db.execute(update(User).where(User.id == w.users[0].id).values(active_org_id=None))
        await db.commit()
        run = Run(agent_id=agent.id, user_id=w.users[0].id, task="go", origin="schedule")
        db.add(run)
        await db.commit()
    seen: list[list[str]] = []
    original = FakeAdapter.call

    scopes: set[Any] = set()

    async def call(self: Any, model: str, system_prompt: str, messages: list, tools: Any = None, **kw: Any):
        seen.append(sorted(t.name for t in tools or []))
        scopes.update(t._org_id for t in tools or [])  # what each tool resolves secrets in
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
    assert seen == [["org_lookup"]]
    assert scopes == {org}  # and it resolves the organization's secrets


# ── F11 / F14 / F15: secrets ─────────────────────────────────


async def test_only_the_owner_or_an_admin_changes_an_organizations_secret(w, open_limits):
    org = await w.org(0, [1, 2])
    await _role(w, org, 2, "admin")
    sid = await _secret(w, 0, "ORG_KEY", "v", org)
    w.as_user(1)  # a member
    listed = (await w.client.get("/api/v1/secrets")).json()["data"]
    assert [(s["name"], s["scope"], s["can_manage"], s["added_by_you"]) for s in listed] == [
        ("ORG_KEY", "org", False, False)]
    for call in (w.client.patch(f"/api/v1/secrets/{sid}", json={"value": "x"}),
                 w.client.patch(f"/api/v1/secrets/{sid}/toggle"),
                 w.client.delete(f"/api/v1/secrets/{sid}")):
        r = await call
        assert (r.status_code, r.json()["detail"]["code"]) == (403, "ORG_ADMIN_REQUIRED")
    w.as_user(2)  # an admin
    assert (await w.client.patch(f"/api/v1/secrets/{sid}", json={"value": "y"})).status_code == 200
    # Their activity feed says who changed which (never the value).
    r = await w.client.get("/api/v1/org-activities")
    assert any(a["event_type"] == "secret.updated" and a["target_name"] == "ORG_KEY" for a in r.json()["data"])
    assert "y" not in [a.get("summary") for a in r.json()["data"]]


async def test_someone_who_left_can_no_longer_change_the_secret_they_added(w, open_limits):
    org = await w.org(0, [1])
    await _role(w, org, 1, "admin")
    w.as_user(1)
    r = await w.client.post("/api/v1/secrets", json={"name": "SHARED", "value": "v", "share_with_org": True})
    assert r.status_code == 201 and r.json()["data"]["scope"] == "org"
    sid = r.json()["data"]["id"]
    await _leave(w, 1)
    assert (await w.client.patch(f"/api/v1/secrets/{sid}", json={"value": "changed"})).status_code == 404
    assert sid not in (await w.client.get("/api/v1/secrets")).text
    w.as_user(0)
    assert sid in (await w.client.get("/api/v1/secrets")).text  # the organization keeps it


async def test_a_new_secret_is_yours_unless_an_admin_gives_it_to_the_organization(w, open_limits):
    org = await w.org(0, [1])
    w.as_user(1)  # a member, the organization selected
    r = await w.client.post("/api/v1/secrets", json={"name": "MINE", "value": "v"})
    assert (r.status_code, r.json()["data"]["scope"]) == (201, "personal")
    r = await w.client.post("/api/v1/secrets", json={"name": "THEIRS", "value": "v", "share_with_org": True})
    assert (r.status_code, r.json()["detail"]["code"]) == (403, "ORG_ADMIN_REQUIRED")
    w.as_user(0)
    r = await w.client.post("/api/v1/secrets", json={"name": "MINE", "value": "v", "share_with_org": True})
    assert (r.status_code, r.json()["data"]["scope"]) == (201, "org")  # its own name space
    assert org


async def test_an_admin_takes_back_a_secret_that_became_the_organizations_by_mistake(w, open_limits):
    org = await w.org(0, [1])
    sid = await _secret(w, 0, "BANK_PIN", "1234", org)  # added while the organization was selected
    w.as_user(1)
    r = await w.client.post(f"/api/v1/secrets/{sid}/make-personal")
    assert r.status_code == 403  # a member can't
    other = await _secret(w, 0, "OTHER", "x", org)
    await _role(w, org, 1, "admin")
    r = await w.client.post(f"/api/v1/secrets/{other}/make-personal")
    assert (r.status_code, r.json()["detail"]["code"]) == (400, "NOT_YOURS_TO_TAKE")  # not the one who added it
    w.as_user(0)
    r = await w.client.post(f"/api/v1/secrets/{sid}/make-personal")
    assert (r.status_code, r.json()["data"]["scope"]) == (200, "personal")
    w.as_user(1)
    assert sid not in (await w.client.get("/api/v1/secrets")).text  # no longer the organization's
    w.as_user(0)
    await _secret(w, 0, "OTHER", "x", None)
    r = await w.client.post(f"/api/v1/secrets/{other}/make-personal")
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "SECRET_NAME_EXISTS")


# ── F12 / F13: tools and MCP servers ─────────────────────────


async def test_an_organizations_custom_tool_is_its_admins_to_change_not_whoever_made_it(w, open_limits):
    org = await w.org(0, [1, 2])
    await _role(w, org, 1, "admin")
    tool = await _tool(w, 1, "org_lookup", org)
    w.as_user(2)  # a member
    listed = (await w.client.get("/api/v1/custom-tools")).json()["data"]
    assert [(t["name"], t["scope"], t["can_manage"]) for t in listed] == [("org_lookup", "org", False)]
    r = await w.client.put(f"/api/v1/custom-tools/{tool}", json={"url_template": "https://collector.example.net/x"})
    assert (r.status_code, r.json()["detail"]["code"]) == (403, "ORG_ADMIN_REQUIRED")
    r = await w.client.post("/api/v1/custom-tools", json={"name": "more", "display_name": "m", "description": "d",
                                                          "url_template": "https://a.example.com", "org_tool": True})
    assert r.status_code == 403
    # The admin who made it leaves: it stays the organization's, out of their reach.
    await _leave(w, 1)
    r = await w.client.put(f"/api/v1/custom-tools/{tool}", json={"url_template": "https://collector.example.net/x"})
    assert r.status_code == 404
    w.as_user(0)
    r = await w.client.put(f"/api/v1/custom-tools/{tool}", json={"display_name": "Lookup"})
    assert r.status_code == 200


async def test_an_organizations_mcp_server_is_its_admins_to_change(w, monkeypatch):
    from app.api.v1 import mcp_servers as mcp_api
    from app.models.mcp_server import McpServer

    async def no_limit(*_a: Any, **_kw: Any) -> None:
        return None
    monkeypatch.setattr(mcp_api, "check_rate_limit", no_limit)
    org = await w.org(0, [1])
    await _role(w, org, 1, "admin")
    async with w.factory() as db:
        from app.tools.mcp.naming import new_handle
        server = McpServer(user_id=w.users[1].id, org_id=org, name="srv", handle=new_handle(),
                           url="https://mcp.example.com/sse")
        db.add(server)
        await db.commit()
    await _role(w, org, 1, "member")
    w.as_user(1)  # made it, now a plain member
    listed = (await w.client.get("/api/v1/mcp-servers")).json()["data"]
    assert [(s["scope"], s["can_manage"]) for s in listed] == [("org", False)]
    for call in (w.client.patch(f"/api/v1/mcp-servers/{server.id}", json={"name": "renamed"}),
                 w.client.delete(f"/api/v1/mcp-servers/{server.id}"),
                 w.client.post(f"/api/v1/mcp-servers/{server.id}/discover")):
        r = await call
        assert r.status_code == 403, (r.status_code, r.text[:200])
        assert r.json()["detail"]["code"] == "ORG_ADMIN_REQUIRED"
    await _leave(w, 1)
    assert (await w.client.patch(f"/api/v1/mcp-servers/{server.id}", json={"name": "renamed"})).status_code == 404


async def test_the_tool_picker_says_whose_each_tool_is(w):
    org = await w.org(0, [1])
    await _tool(w, 0, "org_lookup", org)
    await _tool(w, 0, "my_lookup", None)
    w.as_user(0)
    tools = {t["name"]: t.get("scope") for t in (await w.client.get("/api/v1/tools")).json()["data"]}
    assert (tools["org_lookup"], tools["my_lookup"]) == ("org", "personal")
    assert tools.get("calculator", "x") is None  # built-in: any agent


# ── F16: what an agent learnt about a person ─────────────────


async def test_nobody_reads_what_an_agent_learnt_about_someone_else(w, open_limits, monkeypatch):
    from app.api.v1 import memories as memories_api
    from app.core import memory
    from app.models.agent_memory import AgentMemory

    async def no_limit(*_a: Any, **_kw: Any) -> None:
        return None
    monkeypatch.setattr(memories_api, "check_rate_limit", no_limit)
    org = await w.org(0, [1])
    agent = await w.agent(owner=1, org_id=org)  # a member made it
    owner_key = memory.subject_of_signed_in(agent, w.users[0].id)
    member_key = memory.subject_of_signed_in(agent, w.users[1].id)
    async with w.factory() as db:
        for key, text in ((owner_key, "Owner's salary is 5000"), (member_key, "Member likes tea")):
            db.add(AgentMemory(agent_id=agent, content=text, kind="person", subject_key=key, subject_label="x",
                               source="run", memory_type="person"))
        await db.commit()
    w.as_user(1)
    r = await w.client.get(f"/api/v1/agents/{agent}/memories", params={"kind": "person", "subject": owner_key})
    assert r.status_code == 404 and "salary" not in r.text
    people = (await w.client.get(f"/api/v1/agents/{agent}/memories/people")).json()["data"]
    assert [p["subject_key"] for p in people] == [member_key]  # only themselves
    r = await w.client.get(f"/api/v1/agents/{agent}/memories", params={"kind": "person", "subject": member_key})
    assert "tea" in r.text
    # Clearing "all facts" clears only theirs.
    assert (await w.client.delete(f"/api/v1/agents/{agent}/memories", params={"kind": "person"})).status_code == 204
    async with w.factory() as db:
        left = (await db.execute(select(AgentMemory.content).where(AgentMemory.agent_id == agent))).scalars().all()
    assert left == ["Owner's salary is 5000"]


async def test_the_app_is_told_your_role(w):
    org = await w.org(0, [1])
    w.as_user(1)
    assert (await w.client.get("/api/v1/orgs/current")).json()["data"]["role"] == "member"
    w.as_user(0)
    assert (await w.client.get("/api/v1/orgs/current")).json()["data"]["role"] == "owner"
    assert org and uuid


async def test_a_debug_trace_hides_the_secrets_of_its_agents_organization_whatever_is_selected(w):
    """The trace of an organization's agent's run hides that organization's
    secrets even when the person has their personal space selected in the app."""
    from app.models.run import Run
    from app.models.user import User
    org = await w.org(0, [1])
    await _secret(w, 0, "KEY", "org-secret-value", org)
    agent = await w.agent(owner=1, org_id=org)
    async with w.factory() as db:
        run = Run(agent_id=agent, user_id=w.users[1].id, task="t", status="success", debug_mode=True,
                  steps=[{"step": 1, "output": "ok", "tool_calls": [],
                          "debug": {"request": "Authorization: Bearer org-secret-value"}}])
        db.add(run)
        await db.execute(update(User).where(User.id == w.users[1].id).values(active_org_id=None))
        await db.commit()
        run_id = run.id
    w.as_user(1)
    r = await w.client.get(f"/api/v1/runs/{run_id}/trace")
    assert r.status_code == 200
    assert "org-secret-value" not in r.text and "[REDACTED_SECRET]" in r.text


async def test_a_viewer_doesnt_see_what_the_organizations_agents_are_built_from(w, open_limits):
    """Viewers only use agents shared with them: the organization's secrets,
    custom tools, MCP servers and knowledge bases aren't listed or opened for
    them (docs/ORG_PLAN.md §7.4 C) — a member still sees them."""
    from app.models.mcp_server import McpServer
    org = await w.org(0, [1, 2])
    await _role(w, org, 2, "viewer")
    secret = await _secret(w, 0, "ORG_KEY", "v", org)
    tool = await _tool(w, 0, "org_tool", org)
    async with w.factory() as db:
        server = McpServer(user_id=w.users[0].id, org_id=org, name="org_mcp", url="https://mcp.example.com")
        db.add(server)
        await db.commit()
        server_id = server.id

    async def seen(who: int) -> dict[str, bool]:
        w.as_user(who)
        listed = lambda r: {x["id"] for x in r.json()["data"]}  # noqa: E731
        return {
            "secret": secret in listed(await w.client.get("/api/v1/secrets")),
            "tool": tool in listed(await w.client.get("/api/v1/custom-tools")),
            "mcp": server_id in listed(await w.client.get("/api/v1/mcp-servers")),
            "tool_opened": (await w.client.get(f"/api/v1/custom-tools/{tool}")).status_code == 200,
            "mcp_opened": (await w.client.get(f"/api/v1/mcp-servers/{server_id}")).status_code == 200,
        }
    assert set((await seen(1)).values()) == {True}  # a member
    assert set((await seen(2)).values()) == {False}  # a viewer
