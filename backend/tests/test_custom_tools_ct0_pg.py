"""Custom Tools CT0 — right and safe (docs/CUSTOM_TOOLS_PLAN.md), on real
Postgres against a real HTTP server on a local port: credentials never
follow a redirect to another origin; the host is fixed; arguments are
checked and keep their types; secrets come from the run's scope, are never
sent blank and never shown back; the Test button shows what happened, to
the tool's managers only; names, plans and limits are the space's. Skipped
unless TEST_PG_URL."""

from __future__ import annotations

import json
from typing import Any

import pytest
from sqlalchemy import select, update
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse, Response
from starlette.routing import Route

from tests.mcp_servers import serve
from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


def echo_server(seen: list[dict]) -> Starlette:
    async def echo(r: Request) -> Response:
        body = (await r.body()).decode()
        seen.append({"method": r.method, "path": r.url.path, "query": dict(r.query_params),
                     "headers": {k.lower(): v for k, v in r.headers.items()}, "body": body})
        return JSONResponse({"you_sent": {"query": dict(r.query_params), "auth": r.headers.get("authorization"),
                                          "body": body}})

    async def redirect(r: Request) -> Response:
        return RedirectResponse(r.query_params["to"], status_code=int(r.query_params.get("code", "302")))

    async def status_(r: Request) -> Response:
        return JSONResponse({"error": "nope"}, status_code=int(r.path_params["code"]))

    async def big(r: Request) -> Response:
        return Response("x" * 50_000 + r.headers.get("x-key", ""), media_type="text/plain")

    methods = ["GET", "POST", "PUT", "PATCH", "DELETE"]
    return Starlette(routes=[Route("/echo", echo, methods=methods), Route("/echo/{rest:path}", echo, methods=methods),
                             Route("/redirect", redirect, methods=methods),
                             Route("/status/{code}", status_, methods=methods), Route("/big", big, methods=methods)])


@pytest.fixture()
def setup(w, monkeypatch):
    from app.api.v1 import custom_tools as api
    from app.config import get_settings
    from app.core import database, rate_limit

    async def nothing(*_a: Any, **_kw: Any) -> None:
        return None
    monkeypatch.setattr(api, "check_rate_limit", nothing)
    monkeypatch.setattr(rate_limit, "check_rate_limit", nothing)
    monkeypatch.setattr(get_settings(), "DEBUG", True)  # the test servers are local
    monkeypatch.setattr(database, "AsyncSessionFactory", w.factory)


@pytest.fixture()
def servers(setup):
    seen_a: list[dict] = []
    seen_b: list[dict] = []
    with serve(echo_server(seen_a)) as a, serve(echo_server(seen_b)) as b:
        yield {"a": a, "b": b, "seen_a": seen_a, "seen_b": seen_b}


def _tool(name: str, url: str, **kw: Any) -> dict:
    return {"name": name, "display_name": name.title(), "description": "d", "url_template": url,
            "input_schema": kw.pop("input_schema", {"type": "object", "properties": {}, "required": []}), **kw}


async def _create(w: World, who: int, body: dict):
    w.as_user(who)
    return await w.client.post("/api/v1/custom-tools", json=body)


async def _secret(w: World, who: int, name: str, value: str, org_id: str | None = None, active: bool = True) -> None:
    from app.models.secret import Secret
    from app.utils.crypto import encrypt_api_key
    async with w.factory() as db:
        db.add(Secret(user_id=w.users[who].id, org_id=org_id, name=name, encrypted_value=encrypt_api_key(value),
                      is_active=active))
        await db.commit()


async def _executor(w: World, tool_id: str, who: int = 0, org_id: str | None = None):
    from app.models.custom_tool import CustomTool
    from app.tools.custom_tool_executor import CustomToolExecutor
    async with w.factory() as db:
        ex = CustomToolExecutor.from_model(await db.get(CustomTool, tool_id))
    ex.set_run_context("r", w.users[who].id, org_id)
    return ex


# ── C1: redirects ────────────────────────────────────────────


async def test_credentials_never_follow_a_redirect_to_another_origin(w, servers):
    await _secret(w, 0, "TEAM_KEY", "team-secret-1")
    r = await _create(w, 0, _tool("hop", f"{servers['a']}/redirect", http_method="GET",
                                  query_params_template={"to": f"{servers['b']}/echo"},
                                  headers_template={"X-Key": "{{TEAM_KEY}}", "X-Plain": "p"},
                                  auth_type="bearer", auth_config={"token": "tok-12345"}))
    assert r.status_code == 201, r.text
    out = await (await _executor(w, r.json()["data"]["id"])).execute()
    assert not out.is_error, out.content
    other = servers["seen_b"][-1]["headers"]
    assert "authorization" not in other and "x-key" not in other and other["x-plain"] == "p"
    assert "tok-12345" not in out.content and "team-secret-1" not in out.content


async def test_a_same_origin_307_keeps_the_method_body_and_credentials(w, servers):
    r = await _create(w, 0, _tool("same", f"{servers['a']}/redirect", http_method="POST",
                                  query_params_template={"to": f"{servers['a']}/echo/next", "code": "307"},
                                  body_template={"a": 1}, auth_type="bearer", auth_config={"token": "tok-12345"}))
    await (await _executor(w, r.json()["data"]["id"])).execute()
    last = servers["seen_a"][-1]
    assert (last["method"], last["path"], json.loads(last["body"]), last["headers"]["authorization"]) == (
        "POST", "/echo/next", {"a": 1}, "Bearer tok-12345")
    # to another origin, a 307 goes as a GET without the body or the token
    r = await _create(w, 0, _tool("cross", f"{servers['a']}/redirect", http_method="POST",
                                  query_params_template={"to": f"{servers['b']}/echo", "code": "307"},
                                  body_template={"a": 1}, auth_type="bearer", auth_config={"token": "tok-12345"}))
    await (await _executor(w, r.json()["data"]["id"])).execute()
    last = servers["seen_b"][-1]
    assert (last["method"], last["body"], "authorization" in last["headers"]) == ("GET", "", False)


# ── C2: a fixed host ─────────────────────────────────────────


@pytest.mark.parametrize("url", ["https://{{host}}/x", "https://api.{{env}}.example.com/x", "https://{{h}}",
                                 "https://user:pw@example.com/x", "ftp://example.com"])
async def test_the_host_is_fixed_text(w, setup, url):
    r = await _create(w, 0, _tool("bad_host", url, input_schema={
        "type": "object", "properties": {"host": {"type": "string"}, "env": {"type": "string"},
                                         "h": {"type": "string"}}}))
    assert r.status_code == 422, r.text


async def test_a_bad_host_saved_before_is_refused_when_run(w, servers):
    from app.models.custom_tool import CustomTool
    r = await _create(w, 0, _tool("was_ok", f"{servers['a']}/echo"))
    async with w.factory() as db:
        await db.execute(update(CustomTool).where(CustomTool.id == r.json()["data"]["id"]).values(
            url_template="http://{{h}}/echo"))
        await db.commit()
    out = await (await _executor(w, r.json()["data"]["id"])).execute(h="evil.example")
    assert out.is_error and "host" in out.content


# ── C4, C8: arguments ────────────────────────────────────────

SCHEMA = {"type": "object", "properties": {
    "id": {"type": "string"}, "n": {"type": "integer"}, "flag": {"type": "boolean"}, "note": {"type": "string"}},
    "required": ["id"]}


async def test_arguments_are_checked_and_keep_their_types(w, servers):
    r = await _create(w, 0, _tool("args", f"{servers['a']}/echo/{{{{id}}}}", http_method="POST", input_schema=SCHEMA,
                                  query_params_template={"note": "{{note}}", "fixed": "1"},
                                  headers_template={"X-Note": "{{note}}"},
                                  body_template={"n": "{{n}}", "flag": "{{flag}}", "label": "id={{id}}",
                                                 "note": "{{note}}"}))
    assert r.status_code == 201, r.text
    ex = await _executor(w, r.json()["data"]["id"])
    before = len(servers["seen_a"])
    missing = await ex.execute(n=5)
    assert missing.is_error and "id" in missing.content and len(servers["seen_a"]) == before  # nothing sent
    wrong = await ex.execute(id="a", n="five")
    assert wrong.is_error and "n" in wrong.content and len(servers["seen_a"]) == before
    ok = await ex.execute(id="a b/c", n=5, flag=False)
    assert not ok.is_error, ok.content
    last = servers["seen_a"][-1]
    assert last["path"] == "/echo/a b/c" or last["path"] == "/echo/a%20b%2Fc"
    assert json.loads(last["body"]) == {"n": 5, "flag": False, "label": "id=a b/c"}  # note left out: key dropped
    assert last["query"] == {"fixed": "1"} and "x-note" not in last["headers"]
    ex2 = await _executor(w, r.json()["data"]["id"])
    await ex2.execute(id="a", note="hi")
    assert servers["seen_a"][-1]["query"] == {"note": "hi", "fixed": "1"}
    assert servers["seen_a"][-1]["headers"]["x-note"] == "hi"


# ── C3, C5, C7: secrets ──────────────────────────────────────


async def test_secrets_are_never_sent_blank_and_never_shown_back(w, servers):
    await _secret(w, 0, "API_KEY", "key-abcdef-123")
    r = await _create(w, 0, _tool("sec", f"{servers['a']}/echo", query_params_template={"key": "{{API_KEY}}"},
                                  auth_type="api_key", auth_config={"header_name": "X-Auth", "key": "{{API_KEY}}"}))
    assert r.status_code == 201, r.text
    ex = await _executor(w, r.json()["data"]["id"])
    out = await ex.execute()
    assert not out.is_error, out.content
    last = servers["seen_a"][-1]
    assert last["query"]["key"] == "key-abcdef-123" and last["headers"]["x-auth"] == "key-abcdef-123"
    assert "key-abcdef-123" not in out.content and "•••" in out.content  # the echo and the URL are masked
    # turned off, or another space: the call stops — nothing is sent
    from app.models.secret import Secret
    async with w.factory() as db:
        await db.execute(update(Secret).where(Secret.name == "API_KEY").values(is_active=False))
        await db.commit()
    before = len(servers["seen_a"])
    off = await (await _executor(w, r.json()["data"]["id"])).execute()
    assert off.is_error and "API_KEY" in off.content and len(servers["seen_a"]) == before


async def test_an_unknown_placeholder_is_refused_when_saved(w, servers):
    r = await _create(w, 0, _tool("unk", f"{servers['a']}/echo?k={{{{NOPE}}}}"))
    assert r.status_code == 422 and r.json()["detail"]["code"] == "PLACEHOLDER_UNKNOWN"
    assert r.json()["detail"]["names"] == ["NOPE"]
    await _secret(w, 0, "NOPE", "x-value")
    assert (await _create(w, 0, _tool("unk", f"{servers['a']}/echo?k={{{{NOPE}}}}"))).status_code == 201
    # an organization's tool takes the organization's secrets only
    org = await w.org(0, [1])
    r = await _create(w, 0, {**_tool("unk_org", f"{servers['a']}/echo?k={{{{NOPE}}}}"), "org_tool": True})
    assert r.status_code == 422
    await _secret(w, 0, "NOPE", "org-value", org)
    assert (await _create(w, 0, {**_tool("unk_org", f"{servers['a']}/echo?k={{{{NOPE}}}}"), "org_tool": True})).status_code == 201
    # changing it later is checked too
    tid = (await _create(w, 0, _tool("later", f"{servers['a']}/echo"))).json()["data"]["id"]
    r = await w.client.put(f"/api/v1/custom-tools/{tid}", json={"headers_template": {"X-A": "{{GHOST}}"}})
    assert r.status_code == 422 and r.json()["detail"]["names"] == ["GHOST"]


# ── C6, C15: the Test button ─────────────────────────────────


async def test_the_test_button_shows_what_happened_to_managers_only(w, servers):
    await _secret(w, 0, "API_KEY", "key-abcdef-123")
    tid = (await _create(w, 0, _tool("probe", f"{servers['a']}/status/404", auth_type="bearer",
                                     auth_config={"token": "{{API_KEY}}"}))).json()["data"]["id"]
    r = (await w.client.post(f"/api/v1/custom-tools/{tid}/test", json={"input_params": {}})).json()["data"]
    assert (r["status_code"], r["is_error"], json.loads(r["body"])) == (404, True, {"error": "nope"})
    assert r["request"]["method"] == "GET" and "authorization" in [h.lower() for h in r["request"]["headers"]]
    ok_id = (await _create(w, 0, _tool("probe_ok", f"{servers['a']}/echo", headers_template={"X-K": "{{API_KEY}}"}))).json()["data"]["id"]
    r = (await w.client.post(f"/api/v1/custom-tools/{ok_id}/test", json={"input_params": {}})).json()["data"]
    assert r["status_code"] == 200 and r["latency_ms"] >= 0 and "key-abcdef-123" not in json.dumps(r)
    assert servers["seen_a"][-1]["headers"]["x-k"] == "key-abcdef-123"  # the secret was used
    # an argument problem: nothing sent, said why
    sid = (await _create(w, 0, _tool("probe_args", f"{servers['a']}/echo", input_schema=SCHEMA))).json()["data"]["id"]
    r = (await w.client.post(f"/api/v1/custom-tools/{sid}/test", json={"input_params": {}})).json()["data"]
    assert r["status_code"] == 0 and r["is_error"] and "id" in r["error_message"]
    # an organization's member may use its tools, not test them
    org = await w.org(0, [1])
    oid = (await _create(w, 0, {**_tool("org_probe", f"{servers['a']}/echo"), "org_tool": True})).json()["data"]["id"]
    w.as_user(1)
    assert (await w.client.post(f"/api/v1/custom-tools/{oid}/test", json={"input_params": {}})).status_code == 403
    assert org


async def test_an_answer_is_cut_after_its_secrets_are_masked(w, servers):
    await _secret(w, 0, "API_KEY", "key-abcdef-123")
    tid = (await _create(w, 0, _tool("big", f"{servers['a']}/big", headers_template={"X-Key": "{{API_KEY}}"}))).json()["data"]["id"]
    out = await (await _executor(w, tid)).execute()
    assert len(out.content.encode()) < 11 * 1024 and "truncated" in out.content and "key-abc" not in out.content


# ── C9–C12: names, sizes, plans ──────────────────────────────


async def test_names_are_one_per_space(w, servers):
    org = await w.org(0, [1])
    from app.models.org_member import OrgMember
    async with w.factory() as db:
        await db.execute(update(OrgMember).where(OrgMember.org_id == org, OrgMember.user_id == w.users[1].id)
                         .values(role="admin"))
        await db.commit()
    url = f"{servers['a']}/echo"
    assert (await _create(w, 0, {**_tool("lookup", url), "org_tool": True})).status_code == 201
    second = await _create(w, 1, {**_tool("lookup", url), "org_tool": True})  # another admin, same name
    assert second.status_code == 409 and second.json()["detail"]["code"] == "NAME_EXISTS"
    # a personal tool of the same name is another space
    assert (await _create(w, 0, _tool("lookup", url))).status_code == 201
    # a deleted tool's name can be given again
    tid = (await _create(w, 0, _tool("again", url))).json()["data"]["id"]
    await w.client.delete(f"/api/v1/custom-tools/{tid}")
    assert (await _create(w, 0, _tool("again", url))).status_code == 201
    assert (await _create(w, 0, _tool("mcp_lookup", url))).status_code == 422
    assert (await _create(w, 0, _tool("calculator", url))).status_code == 409


@pytest.mark.parametrize("extra", [
    {"headers_template": {"Host": "evil"}},
    {"headers_template": {"Bad Name": "x"}},
    {"headers_template": {"X-A": "a\nb"}},
    {"headers_template": {f"X-{i}": "v" for i in range(31)}},
    {"body_template": {"blob": "x" * 40_000}},
    {"query_params_template": {"q": "x" * 3000}},
    {"input_schema": {"type": "object", "properties": {"a": {"type": "nonsense"}}}},
    {"input_schema": {"type": "object", "properties": {"a": {"type": "string"}}, "required": ["b"]}},
    {"input_schema": {"type": "object", "properties": {"bad-name": {"type": "string"}}}},
    {"test_payload": {"x": "y" * 20_000}},
])
async def test_what_a_tool_is_made_of_is_bounded(w, setup, extra):
    r = await _create(w, 0, {**_tool("bounded", "https://example.com/x"), **extra})
    assert r.status_code == 422, r.text


async def test_plans_and_limits_are_the_spaces(w, servers, monkeypatch):
    from app.models.organization import Organization
    from app.models.user import User
    from app.schemas import custom_tool as schemas
    from app.api.v1 import custom_tools as api
    monkeypatch.setitem(api.CUSTOM_TOOL_LIMITS, "pro", 2)
    assert schemas.CUSTOM_TOOL_LIMITS is api.CUSTOM_TOOL_LIMITS
    url = f"{servers['a']}/echo"
    org = await w.org(0, [1], tier="pro")
    for n in ("p_one", "p_two"):
        assert (await _create(w, 0, _tool(n, url))).status_code == 201
    assert (await _create(w, 0, _tool("p_three", url))).json()["detail"]["code"] == "LIMIT_REACHED"
    # the organization's count is its own
    assert (await _create(w, 0, {**_tool("o_one", url), "org_tool": True})).status_code == 201
    async with w.factory() as db:
        await db.execute(update(Organization).where(Organization.id == org).values(tier="free"))
        await db.commit()
    r = await _create(w, 0, {**_tool("o_two", url), "org_tool": True})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "PLAN_REQUIRED"
    async with w.factory() as db:
        await db.execute(update(Organization).where(Organization.id == org).values(tier="business"))
        await db.execute(update(User).where(User.id == w.users[0].id).values(tier="free"))
        await db.commit()
    w.users[0].tier = "free"
    assert (await _create(w, 0, _tool("p_four", url))).json()["detail"]["code"] == "PLAN_REQUIRED"
    assert (await _create(w, 0, {**_tool("o_three", url), "org_tool": True})).status_code == 201


async def test_changes_are_audited(w, servers):
    from app.models.audit_log import AuditLog
    tid = (await _create(w, 0, _tool("audited", f"{servers['a']}/echo"))).json()["data"]["id"]
    await w.client.put(f"/api/v1/custom-tools/{tid}", json={"url_template": f"{servers['a']}/echo/v2",
                                                            "auth_type": "bearer", "auth_config": {"token": "t-123456"}})
    await w.client.put(f"/api/v1/custom-tools/{tid}", json={"display_name": "Audited"})  # unchanged fields: no row? still a change
    await w.client.delete(f"/api/v1/custom-tools/{tid}")
    async with w.factory() as db:
        rows = (await db.execute(select(AuditLog.action, AuditLog.details).where(
            AuditLog.user_id == w.users[0].id, AuditLog.action.like("custom_tool.%")).order_by(AuditLog.created_at))).all()
    actions = [a for a, _ in rows]
    assert actions[0] == "custom_tool.created" and actions[-1] == "custom_tool.deleted"
    assert any("changed=auth_type,url_template,auth_config" in d or ("url_template" in d and "auth_config" in d)
               for a, d in rows if a == "custom_tool.updated")
    assert all("t-123456" not in d for _, d in rows)


# ── CT2: trying a tool before saving it ──────────────────────


async def test_a_tool_can_be_tried_before_it_is_saved(w, servers):
    from sqlalchemy import func

    from app.models.custom_tool import CustomTool
    await _secret(w, 0, "API_KEY", "key-abcdef-123")
    async with w.factory() as db:
        before = (await db.execute(select(func.count()).select_from(CustomTool))).scalar_one()
    draft = {"url_template": f"{servers['a']}/echo/{{{{id}}}}", "http_method": "POST", "input_schema": SCHEMA,
             "headers_template": {"X-K": "{{API_KEY}}"}, "body_template": {"n": "{{n}}"}}
    w.as_user(0)
    r = (await w.client.post("/api/v1/custom-tools/try", json={"tool": draft, "input_params": {"id": "7", "n": 3}})).json()
    d = r["data"]
    assert (d["status_code"], d["request"]["method"]) == (200, "POST") and "key-abcdef-123" not in str(d)
    last = servers["seen_a"][-1]
    assert (last["path"], json.loads(last["body"]), last["headers"]["x-k"]) == ("/echo/7", {"n": 3}, "key-abcdef-123")
    async with w.factory() as db:
        assert (await db.execute(select(func.count()).select_from(CustomTool))).scalar_one() == before  # nothing saved
    bad = await w.client.post("/api/v1/custom-tools/try", json={"tool": {**draft, "headers_template": {"X-K": "{{NOPE}}"}}})
    assert bad.status_code == 422 and bad.json()["detail"]["code"] == "PLACEHOLDER_UNKNOWN"
    host = await w.client.post("/api/v1/custom-tools/try", json={"tool": {**draft, "url_template": "http://{{id}}/x"}})
    assert host.status_code == 422


async def test_trying_an_edit_reuses_the_saved_credentials_for_its_managers(w, servers):
    org = await w.org(0, [1])
    tid = (await _create(w, 0, {**_tool("saved_auth", f"{servers['a']}/echo", auth_type="bearer",
                                        auth_config={"token": "tok-12345"}), "org_tool": True})).json()["data"]["id"]
    draft = {"url_template": f"{servers['a']}/echo/edited", "auth_type": "bearer", "org_tool": True}
    d = (await w.client.post("/api/v1/custom-tools/try", json={"tool": draft, "tool_id": tid})).json()["data"]
    assert d["status_code"] == 200 and servers["seen_a"][-1]["headers"]["authorization"] == "Bearer tok-12345"
    assert "tok-12345" not in str(d)
    w.as_user(1)  # a member: may use it, not try it
    assert (await w.client.post("/api/v1/custom-tools/try", json={"tool": draft, "tool_id": tid})).status_code == 403
    assert (await w.client.post("/api/v1/custom-tools/try", json={"tool": draft})).status_code == 403
    assert org


async def test_trying_an_organizations_draft_uses_its_secrets(w, servers):
    org = await w.org(0, [])
    await _secret(w, 0, "ORG_KEY", "org-key-777", org)
    w.as_user(0)
    d = (await w.client.post("/api/v1/custom-tools/try", json={"tool": {
        "url_template": f"{servers['a']}/echo", "headers_template": {"X-K": "{{ORG_KEY}}"}, "org_tool": True}})).json()["data"]
    assert d["status_code"] == 200, d
    assert servers["seen_a"][-1]["headers"]["x-k"] == "org-key-777"
