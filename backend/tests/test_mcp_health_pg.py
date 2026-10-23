"""MCP MC3 — headers from Secrets and a server's health (docs/MCP_SERVERS_PLAN.md
§7.4–7.5), on real Postgres: a header or token naming {{A_SECRET}} gets it
from the server's own scope at each use, and a missing or turned-off one
stops the call; the API shows which secret, never its value. A check that
fails tells the managers once a day; a run's failing calls update the
server at most every few minutes; the servers agents use are checked
every few hours. Skipped unless TEST_PG_URL."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from sqlalchemy import select, update

from tests.mcp_servers import legacy_session_server, serve
from tests.test_mcp_servers_pg import _add, _agent_with, setup  # noqa: F401 — fixtures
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


async def _secret(w: World, who: int, name: str, value: str, org_id: str | None = None, active: bool = True) -> None:
    from app.models.secret import Secret
    from app.utils.crypto import encrypt_api_key
    async with w.factory() as db:
        db.add(Secret(user_id=w.users[who].id, org_id=org_id, name=name, encrypted_value=encrypt_api_key(value),
                      is_active=active))
        await db.commit()


async def _headers_tool(w: World, sid: str, who: int = 0, org_id: str | None = None) -> str:
    from app.core.org_scope import Scope
    from app.tools.registry import get_tools_async
    await w.client.post(f"/api/v1/mcp-servers/{sid}/discover")
    tool = (await _tools(w, sid))["headers"]
    await _on(w, sid, tool)
    loaded = await get_tools_async([tool["call_name"]], Scope(w.users[who].id, org_id))
    return await loaded[0]._run()


async def _notes(w: World, who: int, event: str) -> list[str]:
    from app.models.notification import Notification
    async with w.factory() as db:
        return list((await db.execute(select(Notification.title).where(
            Notification.user_id == w.users[who].id, Notification.event == event))).scalars())


async def test_a_header_and_a_token_can_name_a_secret(w, remote):
    await _secret(w, 0, "TEAM", "ops")
    await _secret(w, 0, "TOKEN", "t0k")
    r = await _add(w, 0, "Desk", remote["url"], headers={"X-Team": "{{TEAM}}", "X-Plain": "p"},
                   auth_type="bearer", auth_config={"token": "{{TOKEN}}"})
    sid = r.json()["data"]["id"]
    seen = json.loads(await _headers_tool(w, sid))
    assert (seen["x-team"], seen["x-plain"], seen["authorization"]) == ("ops", "p", "Bearer t0k")
    detail = (await w.client.get(f"/api/v1/mcp-servers/{sid}")).json()["data"]
    assert detail["secret_refs"] == {"X-Team": "TEAM", "auth": "TOKEN"}
    assert "ops" not in json.dumps(detail) and "t0k" not in json.dumps(detail)


async def test_a_missing_or_turned_off_secret_stops_the_call(w, remote):
    await _secret(w, 0, "OFF", "x", active=False)
    sid = (await _add(w, 0, "Desk", remote["url"], headers={"X-A": "{{OFF}}", "X-B": "{{NOPE}}"})).json()["data"]["id"]
    rep = (await w.client.post(f"/api/v1/mcp-servers/{sid}/discover")).json()["data"]
    assert rep["errors"] == ["The secret NOPE, OFF is missing or turned off (Settings → Secrets)"]


async def test_secrets_come_from_the_servers_own_scope(w, remote):
    org = await w.org(0, [1])
    await _secret(w, 0, "TEAM", "mine")              # the owner's personal one
    await _secret(w, 0, "TEAM", "the-org", org_id=org)
    s = (await _add(w, 0, "OrgDesk", remote["url"], org_server=True, headers={"X-Team": "{{TEAM}}"})).json()["data"]
    seen = json.loads(await _headers_tool(w, s["id"], 0, org))
    assert seen["x-team"] == "the-org"
    # a personal server never reads the organization's
    await _secret(w, 1, "ONLY_ORG", "x", org_id=org)
    p = (await _add(w, 1, "Mine", remote["url"], headers={"X-A": "{{ONLY_ORG}}"})).json()["data"]
    rep = (await w.client.post(f"/api/v1/mcp-servers/{p['id']}/discover")).json()["data"]
    assert rep["errors"] and "ONLY_ORG" in rep["errors"][0]


async def test_a_probe_fills_secrets_from_the_scope_it_will_have(w, remote):
    org = await w.org(0, [])
    await _secret(w, 0, "TEAM", "the-org", org_id=org)
    w.as_user(0)
    personal = (await w.client.post("/api/v1/mcp-servers/probe", json={
        "url": remote["url"], "headers": {"X-Team": "{{TEAM}}"}})).json()["data"]
    assert personal["connected"] is False and personal["reason"] == "secret"
    as_org = (await w.client.post("/api/v1/mcp-servers/probe", json={
        "url": remote["url"], "headers": {"X-Team": "{{TEAM}}"}, "org_server": True})).json()["data"]
    assert as_org["connected"] is True


async def test_a_broken_server_tells_its_managers_once_a_day(w, remote):
    with serve(legacy_session_server()) as base:
        sid = (await _add(w, 0, "Flaky", f"{base}/mcp")).json()["data"]["id"]
        await w.client.post(f"/api/v1/mcp-servers/{sid}/discover")
    from app.models.mcp_server import McpServer
    async with w.factory() as db:
        row = await db.get(McpServer, sid)
        assert row.last_ok_at and row.last_checked_at and row.last_error is None
    for _ in range(2):  # down: two checks, one note
        await w.client.post(f"/api/v1/mcp-servers/{sid}/discover")
    assert await _notes(w, 0, "mcp_server_error") == ["Flaky stopped working"]
    card = next(x for x in (await w.client.get("/api/v1/mcp-servers")).json()["data"] if x["id"] == sid)
    assert card["status"] == "error" and card["last_checked_at"]
    # a day later, still down: told again
    async with w.factory() as db:
        await db.execute(update(McpServer).where(McpServer.id == sid).values(
            notified_at=datetime.now(timezone.utc) - timedelta(days=1, minutes=1)))
        await db.commit()
    await w.client.post(f"/api/v1/mcp-servers/{sid}/discover")
    assert len(await _notes(w, 0, "mcp_server_error")) == 2


async def test_working_again_makes_the_next_failure_news(w):
    from app.models.mcp_server import McpServer
    from app.tools.mcp import health
    with serve(legacy_session_server()) as base:
        url = f"{base}/mcp"
        sid = (await _add(w, 0, "Flaky", url)).json()["data"]["id"]
        await w.client.post(f"/api/v1/mcp-servers/{sid}/discover")
        async with w.factory() as db:
            await db.execute(update(McpServer).where(McpServer.id == sid).values(
                last_error="down", notified_status="error", notified_at=datetime.now(timezone.utc)))
            await db.commit()
        await w.client.post(f"/api/v1/mcp-servers/{sid}/discover")  # works: reset
    async with w.factory() as db:
        assert (await db.get(McpServer, sid)).notified_status is None
    await w.client.post(f"/api/v1/mcp-servers/{sid}/discover")  # down again
    assert len(await _notes(w, 0, "mcp_server_error")) == 1
    assert health.status(await _row(w, sid)) == "error"


async def _row(w: World, sid: str) -> Any:
    from app.models.mcp_server import McpServer
    async with w.factory() as db:
        return await db.get(McpServer, sid)


async def test_a_runs_failing_calls_update_the_server_at_most_every_few_minutes(w, remote):
    from app.core.org_scope import Scope
    from app.models.mcp_server import McpServer
    from app.tools.registry import get_tools_async
    with serve(legacy_session_server()) as base:
        sid = (await _add(w, 0, "Flaky", f"{base}/mcp")).json()["data"]["id"]
        await w.client.post(f"/api/v1/mcp-servers/{sid}/discover")
        add = (await _tools(w, sid))["add"]
        await _on(w, sid, add)
        loaded = await get_tools_async([add["call_name"]], Scope(w.users[0].id, None))
    # the server is gone now
    first = await loaded[0]._run(a=1, b=2)
    assert first.startswith("MCP tool error:")
    row = await _row(w, sid)
    checked = row.last_checked_at
    assert row.last_error and await _notes(w, 0, "mcp_server_error") == ["Flaky stopped working"]
    await loaded[0]._run(a=1, b=2)
    assert (await _row(w, sid)).last_checked_at == checked  # within the debounce: not written again
    async with w.factory() as db:
        await db.execute(update(McpServer).where(McpServer.id == sid).values(
            last_checked_at=datetime.now(timezone.utc) - timedelta(minutes=6)))
        await db.commit()
    await loaded[0]._run(a=1, b=2)
    assert (await _row(w, sid)).last_checked_at > checked
    assert len(await _notes(w, 0, "mcp_server_error")) == 1  # once a day


async def test_a_successful_call_clears_a_failing_server(w, remote):
    from app.core.org_scope import Scope
    from app.models.mcp_server import McpServer
    from app.tools.registry import get_tools_async
    sid = (await _add(w, 0, "Desk", remote["url"])).json()["data"]["id"]
    await w.client.post(f"/api/v1/mcp-servers/{sid}/discover")
    add = (await _tools(w, sid))["add"]
    await _on(w, sid, add)
    async with w.factory() as db:
        await db.execute(update(McpServer).where(McpServer.id == sid).values(last_error="was down"))
        await db.commit()
    loaded = await get_tools_async([add["call_name"]], Scope(w.users[0].id, None))
    assert (await loaded[0]._run(a=1, b=2)).startswith("3")
    row = await _row(w, sid)
    assert row.last_error is None and row.last_ok_at


async def test_the_periodic_check_takes_the_servers_agents_use_that_are_due(w, remote):
    from app.models.mcp_server import McpServer
    from app.tools.mcp import health
    used = (await _add(w, 0, "Used", remote["url"])).json()["data"]["id"]
    idle = (await _add(w, 0, "Idle", remote["url"])).json()["data"]["id"]
    for sid in (used, idle):
        await w.client.post(f"/api/v1/mcp-servers/{sid}/discover")
        await _on(w, sid, (await _tools(w, sid))["add"])
    await _agent_with(w, 0, [(await _tools(w, used))["add"]["call_name"]])
    stale = datetime.now(timezone.utc) - timedelta(hours=7)
    async with w.factory() as db:
        await db.execute(update(McpServer).where(McpServer.id.in_([used, idle])).values(last_checked_at=stale))
        await db.commit()
    assert await health.check_due() == 1
    assert (await _row(w, used)).last_checked_at > stale
    assert (await _row(w, idle)).last_checked_at == stale  # no agent uses it
    assert await health.check_due() == 0  # just checked: not due
