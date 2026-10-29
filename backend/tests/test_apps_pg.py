"""The Apps page (docs/CONNECTIONS_PLAN.md CN1, CN3, CN4) on real Postgres:
the catalogue and a space's connections, connecting in a click (an app with
no sign-in has its tools listed; one with OAuth sends the person to sign in),
one connection per app and space, apps waiting for Heedpilot's own OAuth
client, the plan, turning tools on as chosen, and a Gallery listing that
works with an app. Skipped unless TEST_PG_URL is set."""

from __future__ import annotations

import json
from typing import Any

import pytest
from sqlalchemy import select

from tests.mcp_servers import legacy_session_server, serve
from tests.test_mcp_servers_pg import _add, setup  # noqa: F401 — fixtures
from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


def _app(key: str, url: str, auth: str = "none", client: str = "auto") -> dict:
    return {"key": key, "name": key.title(), "url": url, "auth": auth, "description": "d", "docs": "https://d.example",
            "checked": "connected", "checked_on": "2026-10-29", "suggested_tools": [], "category": "dev",
            "icon": "i-lucide-plug", "client": client, "note": None}


@pytest.fixture()
def catalogue(monkeypatch):
    """A directory of a local app (no sign-in), one that signs in with OAuth,
    and one whose server takes only hand-made clients."""
    from app.api.v1 import apps as apps_api
    from app.tools.mcp import directory
    from app.tools.mcp import oauth as mcp_oauth
    with serve(legacy_session_server()) as base:
        listing = [_app("desk", f"{base}/mcp"), _app("signin", f"{base}/mcp", auth="oauth"),
                   _app("handmade", f"{base}/mcp", auth="oauth", client="preregistered")]
        monkeypatch.setattr(directory, "entries", lambda: listing)
        monkeypatch.setattr(apps_api, "entries", lambda: listing)
        monkeypatch.setattr(apps_api, "check_rate_limit", _nothing)
        started: list[str] = []

        async def start(db: Any, server: Any, user_id: str) -> str:
            started.append(server.app_key)
            return f"https://sign-in.example/authorize?for={server.app_key}"
        monkeypatch.setattr(mcp_oauth, "start", start)
        yield {"started": started}


async def _nothing(*_a: Any, **_kw: Any) -> None:
    return None


async def _apps(w: World) -> dict[str, dict]:
    r = await w.client.get("/api/v1/apps")
    assert r.status_code == 200, r.text
    return {a["key"]: a for a in r.json()["data"]["apps"]}


async def test_connecting_an_app_lists_its_tools_and_turning_them_on_as_chosen(w, catalogue):
    w.as_user(0)
    apps = await _apps(w)
    assert (apps["desk"]["available"], apps["desk"]["connections"]) == (True, [])
    r = await w.client.post("/api/v1/apps/desk/connect", json={})
    assert r.status_code == 200, r.text
    server = r.json()["data"]["server"]
    assert r.json()["data"]["authorization_url"] is None
    assert (server["app_key"], server["tools_total"], server["tool_count"]) == ("desk", 3, 0)  # listed, none on yet

    # Connecting again is the same connection, not a second one.
    again = (await w.client.post("/api/v1/apps/desk/connect", json={})).json()["data"]["server"]
    assert again["id"] == server["id"]
    assert [c["id"] for c in (await _apps(w))["desk"]["connections"]] == [server["id"]]

    # Turned on as the person left the list: one reads on its own, one asks; a stale hash stays off.
    tools = {t["name"]: t for t in (await w.client.get(f"/api/v1/mcp-servers/{server['id']}")).json()["data"]["tools"]}
    choices = [{"id": tools["add"]["id"], "hash": tools["add"]["current_hash"], "on": True, "ask_before": False},
               {"id": tools["fail"]["id"], "hash": "0" * 64, "on": True, "ask_before": True}]
    r = await w.client.post(f"/api/v1/mcp-servers/{server['id']}/tools/apply", json={"tools": choices})
    assert r.status_code == 200, r.text
    after = {t["name"]: t for t in r.json()["data"]["tools"]}
    assert (after["add"]["state"], after["add"]["is_enabled"], after["add"]["ask_before"]) == ("approved", True, False)
    assert (after["fail"]["state"], after["fail"]["is_enabled"]) == ("new", False)
    assert r.json()["data"]["kept"] == ["fail"]
    from app.models.audit_log import AuditLog
    async with w.factory() as db:
        actions = set((await db.execute(select(AuditLog.action).where(
            AuditLog.user_id == w.users[0].id))).scalars())
    assert {"mcp_tool.approved", "mcp_tool.runs_without_asking"} <= actions


async def test_an_app_that_signs_in_sends_the_person_to_its_sign_in(w, catalogue):
    w.as_user(0)
    r = await w.client.post("/api/v1/apps/signin/connect", json={})
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["authorization_url"] == "https://sign-in.example/authorize?for=signin"
    assert data["server"]["needs_sign_in"] is True and data["server"]["status"] == "needs_sign_in"
    assert catalogue["started"] == ["signin"]


async def test_an_app_waiting_for_heedpilots_own_client(w, catalogue, monkeypatch):
    from app.config import get_settings
    w.as_user(0)
    assert (await _apps(w))["handmade"]["available"] is False
    r = await w.client.post("/api/v1/apps/handmade/connect", json={})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "APP_NOT_SET_UP"
    monkeypatch.setattr(get_settings(), "MCP_OAUTH_CLIENTS", json.dumps({"handmade": {"client_id": "abc"}}))
    assert (await _apps(w))["handmade"]["available"] is True
    assert (await w.client.post("/api/v1/apps/handmade/connect", json={})).status_code == 200


async def test_the_plan_and_the_space(w, catalogue):
    from app.models.user import User
    from sqlalchemy import update
    # A free plan connects nothing.
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[2].id).values(tier="free"))
        await db.commit()
    w.users[2].tier = "free"  # the signed-in user as the request sees it
    w.as_user(2)
    r = await w.client.post("/api/v1/apps/desk/connect", json={})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "PLAN_REQUIRED"
    # An organization's connection is its owner's or an admin's to make; a member can't.
    org = await w.org(0, [1])
    w.as_user(1)
    r = await w.client.post("/api/v1/apps/desk/connect", json={"org": True})
    assert r.status_code == 403
    w.as_user(0)
    r = await w.client.post("/api/v1/apps/desk/connect", json={"org": True})
    assert r.status_code == 200 and r.json()["data"]["server"]["scope"] == "org"
    # Its personal and its organization's connections are two.
    personal = (await w.client.post("/api/v1/apps/desk/connect", json={})).json()["data"]["server"]
    assert personal["scope"] == "personal"
    assert org


async def test_a_server_of_the_same_name_added_by_url_doesnt_block_the_app(w, catalogue):
    r = await _add(w, 0, "Desk", "http://127.0.0.1:9/mcp")
    assert r.status_code == 201, r.text
    r = await w.client.post("/api/v1/apps/desk/connect", json={})
    assert r.status_code == 200 and r.json()["data"]["server"]["name"] == "Desk (app)"


async def test_a_gallery_listing_that_works_with_an_app_gets_its_tools_on(w, catalogue):
    from app.api.v1.gallery import _app_tools
    w.as_user(0)
    server = (await w.client.post("/api/v1/apps/desk/connect", json={})).json()["data"]["server"]
    async with w.factory() as db:
        assert await _app_tools(db, w.users[0].id, None, ["desk"]) == [
            {"key": "desk", "name": "Desk", "icon": "i-lucide-plug", "connected": True, "tools": []}]
    tools = {t["name"]: t for t in (await w.client.get(f"/api/v1/mcp-servers/{server['id']}")).json()["data"]["tools"]}
    await w.client.post(f"/api/v1/mcp-servers/{server['id']}/tools/apply", json={"tools": [
        {"id": tools["add"]["id"], "hash": tools["add"]["current_hash"], "on": True}]})
    async with w.factory() as db:
        got = await _app_tools(db, w.users[0].id, None, ["desk", "signin"])
        # Someone else's space: not connected there.
        other = await _app_tools(db, w.users[1].id, None, ["desk"])
    assert got[0]["tools"] == [tools["add"]["call_name"]]
    assert got[1]["connected"] is False  # never connected
    assert other[0]["connected"] is False
