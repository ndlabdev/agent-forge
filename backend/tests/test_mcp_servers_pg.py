"""MCP servers MC0 on real Postgres (docs/MCP_SERVERS_PLAN.md): stable tool
names through display names and renames, header secrecy, names per space,
lookups that never lose a tool, the migration's naming. Skipped unless
TEST_PG_URL is set."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select, update

from tests.mcp_servers import legacy_session_server, sdk_server, serve
from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


@pytest.fixture(scope="module")
def remote():
    with serve(sdk_server()) as sdk, serve(legacy_session_server()) as legacy:
        yield {"sdk": f"{sdk}/mcp", "legacy": f"{legacy}/mcp"}


@pytest.fixture(autouse=True)
def setup(w, monkeypatch):
    from app.api.v1 import mcp_servers as mcp_api
    from app.config import get_settings
    from app.core import database

    async def nothing(*_a: Any, **_kw: Any) -> None:
        return None
    monkeypatch.setattr(mcp_api, "check_rate_limit", nothing)
    monkeypatch.setattr(get_settings(), "DEBUG", True)  # the test servers are local
    monkeypatch.setattr(database, "AsyncSessionFactory", w.factory)


async def _add(w: World, who: int, name: str, url: str, **body: Any):
    w.as_user(who)
    return await w.client.post("/api/v1/mcp-servers", json={"name": name, "url": url, **body})


async def _agent_with(w: World, owner: int, tools: list[str]) -> str:
    from app.models.agent import Agent
    aid = await w.agent(owner)
    async with w.factory() as db:
        await db.execute(update(Agent).where(Agent.id == aid).values(tools=tools))
        await db.commit()
    return aid


async def test_a_server_gets_a_handle_its_tools_stable_names_and_they_run(w, remote):
    from app.core.org_scope import Scope
    from app.tools.registry import get_tools_async
    r = await _add(w, 0, "Helpdesk 220835", remote["sdk"])  # a space: what broke every run
    assert r.status_code == 201, r.text
    s = r.json()["data"]
    assert len(s["handle"]) == 6 and s["transport"] == "auto"
    d = (await w.client.post(f"/api/v1/mcp-servers/{s['id']}/discover")).json()["data"]
    assert (d["tools_found"], d["transport"], d["protocol_version"]) == (2, "streamable_http", "2026-07-28")
    tools = (await w.client.get(f"/api/v1/mcp-servers/{s['id']}")).json()["data"]["tools"]
    names = {t["name"]: t["call_name"] for t in tools}
    for t in tools:  # new tools start off (MC1): turned on, approved
        await w.client.patch(f"/api/v1/mcp-servers/{s['id']}/tools/{t['id']}", json={"is_enabled": True})
    assert names["add"] == f"mcp_{s['handle']}_add"
    picker = {t["name"] for t in (await w.client.get("/api/v1/tools")).json()["data"] if t.get("is_mcp")}
    assert names["add"] in picker
    loaded = await get_tools_async([names["add"]], Scope(w.users[0].id, None))
    assert [t.name for t in loaded] == [names["add"]]
    assert (await loaded[0]._run(a=2, b=3)).startswith("5")
    # renaming it changes nothing for agents
    assert (await w.client.patch(f"/api/v1/mcp-servers/{s['id']}", json={"name": "helpdesk"})).status_code == 200
    again = await get_tools_async([names["add"]], Scope(w.users[0].id, None))
    assert [t.name for t in again] == [names["add"]] and again[0].description.startswith("[MCP server: helpdesk]")


async def test_header_values_never_come_back_and_are_stored_encrypted(w, remote):
    from app.models.mcp_server import McpServer
    r = await _add(w, 0, "With headers", remote["legacy"], headers={"X-Team": "ops", "X-Key": "s3cret-value"},
                   auth_type="basic", auth_config={"username": "ann", "password": "pw"})
    sid = r.json()["data"]["id"]
    assert "s3cret-value" not in r.text
    d = await w.client.get(f"/api/v1/mcp-servers/{sid}")
    assert d.json()["data"]["header_names"] == ["X-Key", "X-Team"] and "s3cret-value" not in d.text
    assert "headers" not in d.json()["data"]
    async with w.factory() as db:
        row = (await db.execute(select(McpServer).where(McpServer.id == sid))).scalar_one()
    assert row.headers_encrypted and "s3cret" not in row.headers_encrypted
    # left out: kept; given: replaced
    await w.client.patch(f"/api/v1/mcp-servers/{sid}", json={"name": "With headers 2"})
    assert (await w.client.get(f"/api/v1/mcp-servers/{sid}")).json()["data"]["header_names"] == ["X-Key", "X-Team"]
    await w.client.patch(f"/api/v1/mcp-servers/{sid}", json={"headers": {"X-Only": "1"}})
    assert (await w.client.get(f"/api/v1/mcp-servers/{sid}")).json()["data"]["header_names"] == ["X-Only"]


async def test_basic_auth_and_headers_reach_the_server_on_a_run(w, remote):
    """The run path (registry → executor) builds the same headers as Test."""
    import base64
    import json

    from app.core.org_scope import Scope
    from app.tools.registry import get_tools_async
    sid = (await _add(w, 0, "Basic one", remote["legacy"], headers={"X-Team": "ops"}, auth_type="basic",
                      auth_config={"username": "ann", "password": "pw"})).json()["data"]["id"]
    await w.client.post(f"/api/v1/mcp-servers/{sid}/discover")
    tools = (await w.client.get(f"/api/v1/mcp-servers/{sid}")).json()["data"]["tools"]
    tool = next(t for t in tools if t["name"] == "headers")
    await w.client.patch(f"/api/v1/mcp-servers/{sid}/tools/{tool['id']}", json={"is_enabled": True})
    name = tool["call_name"]
    [tool] = await get_tools_async([name], Scope(w.users[0].id, None))
    seen = json.loads(await tool._run())
    assert seen["authorization"] == "Basic " + base64.b64encode(b"ann:pw").decode() and seen["x-team"] == "ops"


async def test_names_are_unique_per_space_among_servers_in_use(w):
    org = await w.org(0, [1])
    assert (await _add(w, 0, "Docs", "https://example.com/mcp")).status_code == 201
    assert (await _add(w, 0, "Docs", "https://example.com/mcp")).json()["detail"]["code"] == "NAME_EXISTS"
    # another person's own, and the organization's: other spaces
    assert (await _add(w, 1, "Docs", "https://example.com/mcp")).status_code == 201
    assert (await _add(w, 0, "Docs", "https://example.com/mcp", org_server=True)).status_code == 201
    r = await _add(w, 0, "Docs", "https://example.com/mcp", org_server=True)
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "NAME_EXISTS")
    # a deleted server's name can be given again (it couldn't: the unique key counted deleted ones)
    w.as_user(1)
    mine = (await w.client.get("/api/v1/mcp-servers")).json()["data"]
    own = next(s for s in mine if s["scope"] == "personal")
    assert (await w.client.delete(f"/api/v1/mcp-servers/{own['id']}")).status_code == 204
    assert (await _add(w, 1, "Docs", "https://example.com/mcp")).status_code == 201
    assert org


async def test_a_new_url_is_checked_again_for_what_it_speaks(w, remote):
    sid = (await _add(w, 0, "Moving", remote["sdk"])).json()["data"]["id"]
    await w.client.post(f"/api/v1/mcp-servers/{sid}/discover")
    assert (await w.client.get(f"/api/v1/mcp-servers/{sid}")).json()["data"]["transport"] == "streamable_http"
    await w.client.patch(f"/api/v1/mcp-servers/{sid}", json={"url": remote["legacy"]})
    assert (await w.client.get(f"/api/v1/mcp-servers/{sid}")).json()["data"]["transport"] == "auto"


async def test_test_reports_why_it_failed(w):
    from tests.mcp_servers import _free_port
    r = await _add(w, 0, "Nowhere", f"http://127.0.0.1:{_free_port()}/mcp")
    assert r.status_code == 201, r.text
    sid = r.json()["data"]["id"]
    d = (await w.client.post(f"/api/v1/mcp-servers/{sid}/test")).json()["data"]
    assert (d["connected"], d["reason"]) == (False, "unreachable")
    d = (await w.client.post(f"/api/v1/mcp-servers/{sid}/discover")).json()["data"]
    assert d["errors"] == ["Couldn't reach the server"]


async def test_a_run_loads_its_tool_even_among_many(w):
    """The old lookup took 200 rows of the scope, then filtered: a tool past them was lost."""
    from app.core.org_scope import Scope
    from app.models.mcp_server import McpServer, McpServerTool
    from app.tools.mcp.naming import call_name, new_handle
    from app.tools.registry import get_tools_async
    async with w.factory() as db:
        handle = new_handle()
        server = McpServer(user_id=w.users[0].id, name="Big", handle=handle, url="https://example.com/mcp")
        db.add(server)
        await db.flush()
        db.add_all([McpServerTool(server_id=server.id, name=f"t{i:03d}", call_name=call_name(handle, f"t{i:03d}"),
                                  state="approved", is_enabled=True) for i in range(260)])
        await db.commit()
    want = [call_name(handle, "t259"), call_name(handle, "t001")]
    loaded = await get_tools_async(want, Scope(w.users[0].id, None))
    assert sorted(t.name for t in loaded) == sorted(want)


async def test_members_see_header_names_not_values(w):
    org = await w.org(0, [1])
    sid = (await _add(w, 0, "Team server", "https://example.com/mcp", org_server=True,
                      headers={"X-Key": "org-secret"})).json()["data"]["id"]
    w.as_user(1)
    d = await w.client.get(f"/api/v1/mcp-servers/{sid}")
    assert d.status_code == 200 and "org-secret" not in d.text and d.json()["data"]["header_names"] == ["X-Key"]
    assert org


def test_the_migration_names_tools_exactly_as_the_app_does():
    from app.tools.mcp.naming import call_name
    path = next(Path(__file__).parents[1].glob("alembic/versions/mc0h2a3n4d5l_*.py"))
    spec = importlib.util.spec_from_file_location("mc0", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for tool in ["search", "get.user", "Tìm kiếm", "a" * 200, "x y", "__", "list-items", "search_articles"]:
        assert mod._call_name("k3x9qa", tool) == call_name("k3x9qa", tool)
