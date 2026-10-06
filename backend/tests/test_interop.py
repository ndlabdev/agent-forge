"""MCP / A2A protocol layer (app/interop): era detection, header validation,
standard errors, auth and scopes, tool listing and calls, SSE progress,
A2A 1.0 and 0.3 shapes, task semantics. The agent run itself is faked here
(start_turn / wait_for_run); the live path is covered by the E2E plan
(docs/features/agent-interop-test-cases.md)."""

from __future__ import annotations

import base64
import json
import uuid
from types import SimpleNamespace

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import JSON
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base

engine = create_async_engine("sqlite+aiosqlite:///:memory:")
Session = async_sessionmaker(engine, expire_on_commit=False)
MODERN = "2026-07-28"


@pytest_asyncio.fixture(scope="module", autouse=True)
async def _tables():
    from sqlalchemy.dialects.postgresql import JSONB
    import app.models  # noqa: F401
    for table in Base.metadata.tables.values():
        for col in table.columns:
            if isinstance(col.type, JSONB):
                col.type = JSON()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all, tables=[
            t for n, t in Base.metadata.tables.items() if n not in ("agent_examples", "agent_memories", "kb_chunks")])
    yield


@pytest_asyncio.fixture
async def world(monkeypatch):
    """A Pro user, an MCP+A2A agent, a second (closed) agent, keys, a fake runner."""
    from app.api import deps
    from app.interop import a2a, common, mcp
    from app.models.agent import Agent
    from app.models.chat import ChatMessage, ChatSession
    from app.models.platform_api_key import PlatformApiKey
    from app.models.run import Run
    from app.models.user import User
    from app.utils.security import hash_token

    for mod in (deps, mcp, a2a):
        monkeypatch.setattr(mod, "AsyncSessionFactory", Session)
    import app.core.database as database
    monkeypatch.setattr(database, "AsyncSessionFactory", Session)

    keys: dict[str, str] = {}
    async with Session() as db:
        user = User(email=f"{uuid.uuid4().hex[:8]}@t.test", name="u", tier="pro", credits=100)
        db.add(user)
        await db.flush()
        support = Agent(user_id=user.id, name="Hỗ trợ Acme", description="Answers Acme support questions",
                        system_prompt="s", interop={"mcp": True, "a2a": True, "tool_name": None,
                                                    "tool_description": "Acme product support: plans, billing."})
        closed = Agent(user_id=user.id, name="Private", system_prompt="s", interop=None)
        research = Agent(user_id=user.id, name="Researcher", system_prompt="s", interop={"mcp": True, "a2a": False})
        db.add_all([support, closed, research])
        await db.flush()
        for name, scopes, agent_ids in (
            ("full", ["agents:read", "runs:create", "runs:read"], None),
            ("readonly", ["agents:read"], None),
            ("support_only", ["agents:read", "runs:create", "runs:read"], [support.id]),
        ):
            plain = f"af_live_{name}_{uuid.uuid4().hex}"
            db.add(PlatformApiKey(user_id=user.id, name=name, key_prefix=plain[:12], hashed_key=hash_token(plain),
                                  scopes=scopes, agent_ids=agent_ids))
            keys[name] = plain
        await db.commit()

    outcome = {"mode": "success", "events": [("step_start", {}), ("tool_call", {"tool": "web_search"})]}
    started: list[dict] = []

    async def fake_start_turn(db, caller, agent, task, *, origin, conversation_id=None, research_depth=None):
        if outcome["mode"] == "reject":
            raise common.CallError("Need 3 credits for this run (gemini).")
        if conversation_id:
            session = await db.get(ChatSession, conversation_id)
            if not session or session.agent_id != agent.id:
                raise common.CallError("Unknown conversation_id for this agent")
        else:
            session = ChatSession(agent_id=agent.id, user_id=caller.user.id, title=task[:40], origin=origin)
            db.add(session)
            await db.flush()
        run = Run(agent_id=agent.id, user_id=caller.user.id, task=task, status="pending", origin=origin,
                  research={"depth": research_depth} if research_depth else None)
        db.add(run)
        await db.flush()
        db.add(ChatMessage(session_id=session.id, sequence=1, role="assistant", content="", run_id=run.id))
        await db.commit()
        started.append({"task": task, "origin": origin, "depth": research_depth, "run_id": run.id})
        return common.Turn(run_id=run.id, conversation_id=session.id)

    async def fake_wait(run_id, timeout, on_event=None):
        for ev, data in outcome["events"]:
            if on_event:
                await on_event(ev, data)
        async with Session() as db:
            run = await db.get(Run, run_id)
            if outcome["mode"] == "slow":
                run.status = "running"
            elif outcome["mode"] == "fail":
                run.status, run.error_message = "error", "AI provider rate limit exceeded."
            else:
                run.status, run.result, run.credits_used = "success", "Gói Pro: 2 TB [S1].", 3
                run.sources = [{"id": "S1", "title": "Pricing", "url": "https://acme.example/pricing", "snippet": "2 TB"}]
            await db.commit()
        return outcome["mode"] != "slow"

    monkeypatch.setattr(common, "start_turn", fake_start_turn)
    monkeypatch.setattr(common, "wait_for_run", fake_wait)

    from app import create_app
    from app.core.database import get_db
    app = create_app()

    async def _db():
        async with Session() as s:
            yield s
    app.dependency_overrides[get_db] = _db
    client = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    yield SimpleNamespace(client=client, keys=keys, user=user, support=support, closed=closed, research=research,
                          outcome=outcome, started=started)
    await client.aclose()


# ── helpers ──────────────────────────────────────────────────


def legacy_headers(key, version="2025-11-25", sse=False):
    h = {"Authorization": f"Bearer {key}", "Content-Type": "application/json",
         "Accept": "application/json, text/event-stream" if sse else "application/json"}
    if version:
        h["MCP-Protocol-Version"] = version
    return h


def modern(method, params=None, id_=1, name=None, key=None, sse=False, **meta_extra):
    meta = {"io.modelcontextprotocol/protocolVersion": MODERN, "io.modelcontextprotocol/clientCapabilities": {},
            "io.modelcontextprotocol/clientInfo": {"name": "t", "version": "1"}, **meta_extra}
    body = {"jsonrpc": "2.0", "id": id_, "method": method, "params": {**(params or {}), "_meta": meta}}
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json",
               "Accept": "application/json, text/event-stream" if sse else "application/json",
               "MCP-Protocol-Version": MODERN, "Mcp-Method": method}
    if name is not None:
        headers["Mcp-Name"] = name
    return body, headers


def rpc(method, params=None, id_=1):
    return {"jsonrpc": "2.0", "id": id_, "method": method, **({"params": params} if params is not None else {})}


def sse_messages(text: str) -> list[dict]:
    return [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: ")]


# ── MCP: legacy era ──────────────────────────────────────────


@pytest.mark.asyncio
class TestMcpLegacy:
    async def test_initialize_negotiates_and_issues_no_session(self, world):
        c, k = world.client, world.keys["full"]
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k, version=None),
                         json=rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                                 "clientInfo": {"name": "x", "version": "1"}}))
        res = r.json()["result"]
        assert r.status_code == 200 and res["protocolVersion"] == "2025-06-18"
        assert res["capabilities"] == {"tools": {"listChanged": False}, "resources": {"listChanged": False}}
        assert res["serverInfo"]["name"] == "agentforge"
        assert "mcp-session-id" not in r.headers and "resultType" not in res
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k, version=None),
                         json=rpc("initialize", {"protocolVersion": "1999-01-01", "capabilities": {}}))
        assert r.json()["result"]["protocolVersion"] == "2025-11-25"  # our latest legacy

    async def test_initialized_notification_and_ping(self, world):
        c, k = world.client, world.keys["full"]
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k), json={"jsonrpc": "2.0", "method": "notifications/initialized"})
        assert r.status_code == 202 and r.content == b""
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k), json=rpc("ping"))
        assert r.json() == {"jsonrpc": "2.0", "id": 1, "result": {}}

    async def test_tools_list_deterministic_unique_and_era_shaped(self, world):
        c, k = world.client, world.keys["full"]
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k), json=rpc("tools/list"))
        tools = r.json()["result"]["tools"]
        names = [t["name"] for t in tools]
        assert names == ["ho_tro_acme", "researcher", "get_run_result"]  # closed agent absent, ASCII slug
        support = tools[0]
        assert support["description"].startswith("Acme product support") and support["title"] == "Hỗ trợ Acme"
        assert support["inputSchema"]["required"] == ["task"] and support["inputSchema"]["additionalProperties"] is False
        assert support["inputSchema"]["properties"]["deep_research"]["enum"] == ["quick", "standard"]  # Pro plan
        assert "outputSchema" in support
        r2 = await c.post("/api/v1/mcp", headers=legacy_headers(k), json=rpc("tools/list"))
        assert [t["name"] for t in r2.json()["result"]["tools"]] == names
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k, "2025-03-26"), json=rpc("tools/list"))
        assert "outputSchema" not in r.json()["result"]["tools"][0]  # before structured content existed

    async def test_call_completes_with_text_and_structured_content(self, world):
        c, k = world.client, world.keys["full"]
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k),
                         json=rpc("tools/call", {"name": "ho_tro_acme", "arguments": {"task": "Gói Pro bao nhiêu?"}}))
        res = r.json()["result"]
        assert res["isError"] is False and "Gói Pro: 2 TB [S1]" in res["content"][0]["text"]
        assert "[S1] Pricing — https://acme.example/pricing" in res["content"][0]["text"]
        sc = res["structuredContent"]
        assert sc["status"] == "completed" and sc["credits_used"] == 3 and sc["conversation_id"]
        assert world.started[-1]["origin"] == "mcp"
        # continue the conversation
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k), json=rpc("tools/call", {
            "name": "ho_tro_acme", "arguments": {"task": "Còn Business?", "conversation_id": sc["conversation_id"]}}))
        assert r.json()["result"]["structuredContent"]["conversation_id"] == sc["conversation_id"]

    async def test_slow_run_returns_run_id_then_get_run_result(self, world):
        c, k = world.client, world.keys["full"]
        world.outcome["mode"] = "slow"
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k), json=rpc("tools/call", {
            "name": "researcher", "arguments": {"task": "Thị trường xe điện", "deep_research": "quick"}}))
        res = r.json()["result"]
        assert res["structuredContent"]["status"] == "running" and "get_run_result" in res["content"][0]["text"]
        assert world.started[-1]["depth"] == "quick"
        world.outcome["mode"] = "success"
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k), json=rpc("tools/call", {
            "name": "get_run_result", "arguments": {"run_id": res["structuredContent"]["run_id"]}}))
        assert r.json()["result"]["structuredContent"]["status"] == "completed"

    async def test_business_errors_are_tool_errors(self, world):
        c, k = world.client, world.keys["full"]
        world.outcome["mode"] = "reject"
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k),
                         json=rpc("tools/call", {"name": "ho_tro_acme", "arguments": {"task": "x"}}))
        assert r.status_code == 200 and r.json()["result"] == {
            "content": [{"type": "text", "text": "Need 3 credits for this run (gemini)."}], "isError": True}
        world.outcome["mode"] = "fail"
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k),
                         json=rpc("tools/call", {"name": "ho_tro_acme", "arguments": {"task": "x"}}))
        res = r.json()["result"]
        assert res["isError"] is True and "rate limit" in res["content"][0]["text"]
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k), json=rpc("tools/call", {
            "name": "ho_tro_acme", "arguments": {"task": "x", "deep_research": "deep"}}))  # not on Pro
        assert r.json()["result"]["isError"] is True

    async def test_protocol_errors(self, world):
        c, k = world.client, world.keys["full"]
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k), json=rpc("tools/call", {"name": "nope", "arguments": {}}))
        assert r.json()["error"]["code"] == -32602
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k), json=rpc("tools/call", {
            "name": "ho_tro_acme", "arguments": {"task": "x", "extra": 1}}))
        assert r.json()["error"]["code"] == -32602
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k), json=rpc("prompts/list"))
        assert r.json()["error"]["code"] == -32601 and r.status_code == 200
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k), content=b"{not json")
        assert r.status_code == 400 and r.json()["error"]["code"] == -32700
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k), json=[rpc("ping")])
        assert r.status_code == 400 and r.json()["error"]["code"] == -32600
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k, "2024-01-01"), json=rpc("tools/list"))
        assert r.status_code == 400
        assert (await c.get("/api/v1/mcp")).status_code == 405
        assert (await c.delete("/api/v1/mcp")).headers["allow"] == "POST"

    async def test_sse_progress_then_result(self, world):
        c, k = world.client, world.keys["full"]
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k, sse=True), json=rpc("tools/call", {
            "name": "ho_tro_acme", "arguments": {"task": "x"}, "_meta": {"progressToken": "p1"}}))
        assert r.headers["content-type"].startswith("text/event-stream") and r.headers["x-accel-buffering"] == "no"
        msgs = sse_messages(r.text)
        progress = [m for m in msgs if m.get("method") == "notifications/progress"]
        assert [p["params"]["message"] for p in progress] == ["Thinking…", "Searching the web…"]
        assert [p["params"]["progress"] for p in progress] == [1, 2] and progress[0]["params"]["progressToken"] == "p1"
        assert msgs[-1]["id"] == 1 and msgs[-1]["result"]["structuredContent"]["status"] == "completed"
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k, sse=True), json=rpc("tools/call", {
            "name": "ho_tro_acme", "arguments": {"task": "x"}}))  # no token → no progress
        assert [m.get("method") for m in sse_messages(r.text)] == [None]


# ── MCP: modern era (2026-07-28) ─────────────────────────────


@pytest.mark.asyncio
class TestMcpModern:
    async def test_discover_and_list_shapes(self, world):
        c, k = world.client, world.keys["full"]
        body, h = modern("server/discover", key=k)
        res = (await c.post("/api/v1/mcp", headers=h, json=body)).json()["result"]
        assert res["resultType"] == "complete" and res["supportedVersions"][0] == MODERN
        assert "2025-11-25" in res["supportedVersions"] and res["cacheScope"] == "private" and res["ttlMs"] > 0
        assert res["_meta"]["io.modelcontextprotocol/serverInfo"]["name"] == "agentforge"
        body, h = modern("tools/list", key=k)
        res = (await c.post("/api/v1/mcp", headers=h, json=body)).json()["result"]
        assert res["resultType"] == "complete" and res["cacheScope"] == "private" and res["ttlMs"] == 60000
        assert [t["name"] for t in res["tools"]][-1] == "get_run_result"

    async def test_call_with_mcp_name_header_plain_and_base64(self, world):
        c, k = world.client, world.keys["full"]
        body, h = modern("tools/call", {"name": "ho_tro_acme", "arguments": {"task": "x"}}, key=k, name="ho_tro_acme")
        res = (await c.post("/api/v1/mcp", headers=h, json=body)).json()["result"]
        assert res["resultType"] == "complete" and res["structuredContent"]["status"] == "completed"
        enc = "=?base64?" + base64.b64encode(b"ho_tro_acme").decode() + "?="
        body, h = modern("tools/call", {"name": "ho_tro_acme", "arguments": {"task": "x"}}, key=k, name=enc)
        assert (await c.post("/api/v1/mcp", headers=h, json=body)).status_code == 200

    async def test_validation_errors(self, world):
        c, k = world.client, world.keys["full"]
        body, h = modern("tools/call", {"name": "ho_tro_acme", "arguments": {"task": "x"}}, key=k, name="other")
        r = await c.post("/api/v1/mcp", headers=h, json=body)
        assert r.status_code == 400 and r.json()["error"]["code"] == -32020
        body, h = modern("tools/call", {"name": "ho_tro_acme", "arguments": {"task": "x"}}, key=k)  # no Mcp-Name
        assert (await c.post("/api/v1/mcp", headers=h, json=body)).json()["error"]["code"] == -32020
        body, h = modern("tools/list", key=k)
        h["Mcp-Method"] = "tools/call"
        assert (await c.post("/api/v1/mcp", headers=h, json=body)).json()["error"]["code"] == -32020
        body, h = modern("tools/list", key=k)
        del body["params"]["_meta"]["io.modelcontextprotocol/clientCapabilities"]
        r = await c.post("/api/v1/mcp", headers=h, json=body)
        assert r.status_code == 400 and r.json()["error"]["code"] == -32602
        body, h = modern("tools/list", key=k)
        body["params"]["_meta"]["io.modelcontextprotocol/protocolVersion"] = "2027-01-01"
        h["MCP-Protocol-Version"] = "2027-01-01"
        r = await c.post("/api/v1/mcp", headers=h, json=body)
        assert r.status_code == 400 and r.json()["error"]["code"] == -32022
        assert MODERN in r.json()["error"]["data"]["supported"]
        body, h = modern("ping", key=k)  # removed in 2026-07-28
        r = await c.post("/api/v1/mcp", headers=h, json=body)
        assert r.status_code == 404 and r.json()["error"]["code"] == -32601


# ── MCP: auth, scopes, keys, endpoints ───────────────────────


@pytest.mark.asyncio
class TestMcpAuth:
    async def test_auth_required_and_session_tokens_rejected(self, world):
        c = world.client
        r = await c.post("/api/v1/mcp", headers={"Content-Type": "application/json"}, json=rpc("tools/list"))
        assert r.status_code == 401 and r.headers["www-authenticate"].startswith("Bearer")
        r = await c.post("/api/v1/mcp", headers=legacy_headers("eyJhbGciOiJIUzI1NiJ9.x.y"), json=rpc("tools/list"))
        assert r.status_code == 401
        r = await c.post("/api/v1/mcp", headers=legacy_headers("af_live_wrong"), json=rpc("tools/list"))
        assert r.status_code == 401
        h = {"X-API-Key": world.keys["full"], "Content-Type": "application/json", "MCP-Protocol-Version": "2025-11-25"}
        assert (await c.post("/api/v1/mcp", headers=h, json=rpc("tools/list"))).status_code == 200

    async def test_scopes(self, world):
        c, k = world.client, world.keys["readonly"]
        assert (await c.post("/api/v1/mcp", headers=legacy_headers(k), json=rpc("tools/list"))).status_code == 200
        r = await c.post("/api/v1/mcp", headers=legacy_headers(k),
                         json=rpc("tools/call", {"name": "ho_tro_acme", "arguments": {"task": "x"}}))
        assert r.status_code == 403 and 'scope="runs:create"' in r.headers["www-authenticate"]

    async def test_key_limited_to_agents_and_single_agent_endpoint(self, world):
        c = world.client
        r = await c.post("/api/v1/mcp", headers=legacy_headers(world.keys["support_only"]), json=rpc("tools/list"))
        assert [t["name"] for t in r.json()["result"]["tools"]] == ["ho_tro_acme", "get_run_result"]
        r = await c.post("/api/v1/mcp", headers=legacy_headers(world.keys["support_only"]),
                         json=rpc("tools/call", {"name": "researcher", "arguments": {"task": "x"}}))
        assert r.json()["error"]["code"] == -32602
        r = await c.post(f"/api/v1/mcp/agents/{world.research.id}", headers=legacy_headers(world.keys["full"]),
                         json=rpc("tools/list"))
        assert [t["name"] for t in r.json()["result"]["tools"]] == ["researcher", "get_run_result"]
        for agent_id in (world.closed.id, "nope"):
            r = await c.post(f"/api/v1/mcp/agents/{agent_id}", headers=legacy_headers(world.keys["full"]),
                             json=rpc("tools/list"))
            assert r.status_code == 404

    async def test_bad_origin_rejected_known_allowed(self, world):
        c, k = world.client, world.keys["full"]
        h = {**legacy_headers(k), "Origin": "https://evil.example"}
        assert (await c.post("/api/v1/mcp", headers=h, json=rpc("tools/list"))).status_code == 403
        h["Origin"] = "http://localhost:3000"
        assert (await c.post("/api/v1/mcp", headers=h, json=rpc("tools/list"))).status_code == 200

    async def test_get_run_result_only_for_own_runs(self, world):
        c = world.client
        from app.models.run import Run
        async with Session() as db:
            other = Run(agent_id=world.support.id, user_id="someone-else", task="t", status="success", result="secret")
            db.add(other)
            await db.commit()
        r = await c.post("/api/v1/mcp", headers=legacy_headers(world.keys["full"]),
                         json=rpc("tools/call", {"name": "get_run_result", "arguments": {"run_id": other.id}}))
        res = r.json()["result"]
        assert res["isError"] is True and "secret" not in json.dumps(res)


# ── A2A ──────────────────────────────────────────────────────


def a2a_headers(key, version="1.0", sse=False):
    h = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    if version is not None:
        h["A2A-Version"] = version
    if sse:
        h["Accept"] = "text/event-stream"
    return h


def send(text="Hello", version="1.0", **extra):
    msg: dict = {"messageId": str(uuid.uuid4()), "parts": [{"text": text} if version == "1.0" else {"kind": "text", "text": text}],
                 "role": "ROLE_USER" if version == "1.0" else "user", **extra}
    if version != "1.0":
        msg["kind"] = "message"
    return msg


@pytest.mark.asyncio
class TestA2A:
    async def test_card_is_public_hybrid_and_only_when_enabled(self, world):
        c = world.client
        r = await c.get(f"/api/v1/a2a/agents/{world.support.id}/.well-known/agent-card.json")
        card = r.json()
        assert r.status_code == 200 and card["name"] == "Hỗ trợ Acme"
        assert [(i["protocolBinding"], i["protocolVersion"]) for i in card["supportedInterfaces"]] == [
            ("JSONRPC", "1.0"), ("JSONRPC", "0.3")]
        assert card["supportedInterfaces"][0]["url"].endswith(f"/api/v1/a2a/agents/{world.support.id}")
        assert card["capabilities"] == {"streaming": True, "pushNotifications": False, "extendedAgentCard": False}
        assert card["url"] == card["supportedInterfaces"][0]["url"] and card["protocolVersion"] == "0.3.0"
        assert card["securitySchemes"]["bearer"]["httpAuthSecurityScheme"]["scheme"] == "Bearer"
        for agent in (world.research, world.closed):  # MCP-only / closed
            assert (await c.get(f"/api/v1/a2a/agents/{agent.id}/.well-known/agent-card.json")).status_code == 404

    async def test_send_blocking_v1(self, world):
        c, k = world.client, world.keys["full"]
        r = await c.post(f"/api/v1/a2a/agents/{world.support.id}", headers=a2a_headers(k),
                         json=rpc("SendMessage", {"message": send("Gói Pro?")}))
        task = r.json()["result"]["task"]
        assert task["status"]["state"] == "TASK_STATE_COMPLETED" and task["contextId"]
        art = task["artifacts"][0]
        assert art["parts"][0] == {"text": "Gói Pro: 2 TB [S1]."}
        assert art["parts"][1]["data"]["sources"][0]["url"] == "https://acme.example/pricing"
        assert task["history"][0]["role"] == "ROLE_USER" and "kind" not in task
        assert world.started[-1]["origin"] == "a2a"
        # continue in the same context
        r = await c.post(f"/api/v1/a2a/agents/{world.support.id}", headers=a2a_headers(k),
                         json=rpc("SendMessage", {"message": send("Còn Business?", contextId=task["contextId"])}))
        assert r.json()["result"]["task"]["contextId"] == task["contextId"]

    async def test_send_v03_default_when_header_empty(self, world):
        c, k = world.client, world.keys["full"]
        r = await c.post(f"/api/v1/a2a/agents/{world.support.id}", headers=a2a_headers(k, version=None),
                         json=rpc("message/send", {"message": send(version="0.3"), "configuration": {"blocking": True}}))
        task = r.json()["result"]
        assert task["kind"] == "task" and task["status"]["state"] == "completed"
        assert task["artifacts"][0]["parts"][0] == {"kind": "text", "text": "Gói Pro: 2 TB [S1]."}
        r = await c.post(f"/api/v1/a2a/agents/{world.support.id}", headers=a2a_headers(k, version=None),
                         json=rpc("SendMessage", {"message": send()}))
        assert r.json()["error"]["code"] == -32601  # a 1.0 name under 0.3

    async def test_return_immediately_then_get_and_list(self, world):
        c, k = world.client, world.keys["full"]
        world.outcome["mode"] = "slow"
        r = await c.post(f"/api/v1/a2a/agents/{world.support.id}", headers=a2a_headers(k),
                         json=rpc("SendMessage", {"message": send(), "configuration": {"returnImmediately": True}}))
        task = r.json()["result"]["task"]
        assert task["status"]["state"] == "TASK_STATE_SUBMITTED"
        world.outcome["mode"] = "success"
        from app.interop import common
        await common.wait_for_run(task["id"], 1)  # the fake runner finishes it
        r = await c.post(f"/api/v1/a2a/agents/{world.support.id}", headers=a2a_headers(k),
                         json=rpc("GetTask", {"id": task["id"], "historyLength": 0}))
        got = r.json()["result"]
        assert got["status"]["state"] == "TASK_STATE_COMPLETED" and "history" not in got
        r = await c.post(f"/api/v1/a2a/agents/{world.support.id}", headers=a2a_headers(k),
                         json=rpc("ListTasks", {"contextId": task["contextId"]}))
        lst = r.json()["result"]
        assert lst["totalSize"] == 1 and lst["tasks"][0]["id"] == task["id"] and lst["nextPageToken"] == ""

    async def test_task_and_context_rules(self, world):
        c, k = world.client, world.keys["full"]
        url = f"/api/v1/a2a/agents/{world.support.id}"
        r = await c.post(url, headers=a2a_headers(k), json=rpc("SendMessage", {"message": send(contextId="made-up")}))
        assert r.json()["error"]["code"] == -32602  # rejected, never a new contextId
        r = await c.post(url, headers=a2a_headers(k), json=rpc("SendMessage", {"message": send(taskId="nope")}))
        assert r.json()["error"]["code"] == -32001
        done = (await c.post(url, headers=a2a_headers(k), json=rpc("SendMessage", {"message": send()}))).json()["result"]["task"]
        r = await c.post(url, headers=a2a_headers(k), json=rpc("SendMessage", {"message": send(taskId=done["id"])}))
        assert r.json()["error"]["code"] == -32004
        r = await c.post(url, headers=a2a_headers(k), json=rpc("CancelTask", {"id": done["id"]}))
        assert r.json()["error"]["code"] == -32002
        r = await c.post(url, headers=a2a_headers(k), json=rpc("GetTask", {"id": "nope"}))
        assert r.json()["error"]["code"] == -32001
        r = await c.post(url, headers=a2a_headers(k), json=rpc("SubscribeToTask", {"id": done["id"]}))
        assert r.json()["error"]["code"] == -32004

    async def test_unsupported_inputs_versions_and_features(self, world):
        c, k = world.client, world.keys["full"]
        url = f"/api/v1/a2a/agents/{world.support.id}"
        msg = send()
        msg["parts"] = [{"raw": "aGk=", "filename": "a.png", "mediaType": "image/png"}]
        assert (await c.post(url, headers=a2a_headers(k), json=rpc("SendMessage", {"message": msg}))).json()["error"]["code"] == -32005
        r = await c.post(url, headers=a2a_headers(k, "2.0"), json=rpc("SendMessage", {"message": send()}))
        assert r.status_code == 400 and r.json()["error"]["code"] == -32009
        r = await c.post(url, headers=a2a_headers(k), json=rpc("CreateTaskPushNotificationConfig", {}))
        assert r.json()["error"]["code"] == -32003
        r = await c.post(url, headers=a2a_headers(k), json=rpc("GetExtendedAgentCard"))
        assert r.json()["error"]["code"] == -32007
        r = await c.post(url, headers=a2a_headers(world.keys["readonly"]), json=rpc("SendMessage", {"message": send()}))
        assert r.status_code == 403
        r = await c.post(f"/api/v1/a2a/agents/{world.research.id}", headers=a2a_headers(k),
                         json=rpc("SendMessage", {"message": send()}))
        assert r.status_code == 404  # MCP-only agent

    async def test_business_failure_is_a_rejected_task(self, world):
        c, k = world.client, world.keys["full"]
        world.outcome["mode"] = "reject"
        r = await c.post(f"/api/v1/a2a/agents/{world.support.id}", headers=a2a_headers(k),
                         json=rpc("SendMessage", {"message": send()}))
        task = r.json()["result"]["task"]
        assert task["status"]["state"] == "TASK_STATE_REJECTED"
        assert "credits" in task["status"]["message"]["parts"][0]["text"]

    async def test_streaming_v1_and_v03(self, world):
        c, k = world.client, world.keys["full"]
        url = f"/api/v1/a2a/agents/{world.support.id}"
        r = await c.post(url, headers=a2a_headers(k, sse=True), json=rpc("SendStreamingMessage", {"message": send()}))
        items = [m["result"] for m in sse_messages(r.text)]
        kinds = [next(iter(i)) for i in items]
        assert kinds == ["task", "statusUpdate", "statusUpdate", "artifactUpdate", "statusUpdate"]
        assert items[1]["statusUpdate"]["status"]["message"]["parts"][0]["text"] == "Thinking…"
        assert items[-1]["statusUpdate"]["status"]["state"] == "TASK_STATE_COMPLETED"
        assert items[3]["artifactUpdate"]["artifact"]["parts"][0]["text"].startswith("Gói Pro")
        r = await c.post(url, headers=a2a_headers(k, None, sse=True), json=rpc("message/stream", {"message": send(version="0.3")}))
        items = [m["result"] for m in sse_messages(r.text)]
        assert [i["kind"] for i in items] == ["task", "status-update", "status-update", "artifact-update", "status-update"]
        assert items[-1]["final"] is True and items[-1]["status"]["state"] == "completed"


# ── settings API ─────────────────────────────────────────────


@pytest.mark.asyncio
async def test_interop_settings_api(world):
    from app.api.deps import get_current_user
    from app.models.agent import Agent
    c = world.client
    c._transport.app.dependency_overrides[get_current_user] = lambda: world.user
    r = await c.get(f"/api/v1/agents/{world.closed.id}/interop")
    d = r.json()["data"]
    assert d["mcp"] is False and d["urls"]["mcp_agent"].endswith(f"/api/v1/mcp/agents/{world.closed.id}")
    r = await c.put(f"/api/v1/agents/{world.closed.id}/interop", json={"mcp": True, "a2a": True, "tool_name": "private_bot",
                                                                         "tool_description": "Private helper"})
    assert r.json()["data"]["mcp"] is True and r.json()["data"]["effective_tool_name"] == "private_bot"
    r = await c.put(f"/api/v1/agents/{world.closed.id}/interop", json={"mcp": True, "tool_name": "bad name!"})
    assert r.status_code == 422
    r = await c.put(f"/api/v1/agents/{world.closed.id}/interop", json={"mcp": True, "tool_name": "get_run_result"})
    assert r.status_code == 422
    async with Session() as db:
        a = await db.get(Agent, world.closed.id)
        a.approval_config = {"enabled": True, "tools": ["email_send"]}
        await db.commit()
    r = await c.put(f"/api/v1/agents/{world.closed.id}/interop", json={"mcp": True})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "APPROVALS_ENABLED"
    r = await c.post("/api/v1/mcp", headers=legacy_headers(world.keys["full"]),
                     json=rpc("tools/call", {"name": "private_bot", "arguments": {"task": "x"}}))
    assert r.json()["result"]["isError"] is True and "approvals" in r.json()["result"]["content"][0]["text"]



def test_a_key_may_hold_every_scope():
    """Found by the UI test: the key dialog selects all 15 scopes by default and
    the schema capped them at 10, so creating a key with defaults always failed."""
    from app.schemas.platform_key import VALID_SCOPES, PlatformKeyCreate
    key = PlatformKeyCreate(name="k", scopes=sorted(VALID_SCOPES), agent_ids=["a1"])
    assert len(key.scopes) == len(VALID_SCOPES) == 15 and key.agent_ids == ["a1"]


# ── MCP Apps: artifacts in the client's conversation ─────────


async def _enable_artifacts(world):
    from app.models.agent import Agent
    async with Session() as db:
        agent = await db.get(Agent, world.support.id)
        agent.tools = ["web_search", "create_artifact", "update_artifact"]
        await db.commit()


@pytest.mark.asyncio
async def test_mcp_apps_tool_links_ui_only_for_artifact_agents(world):
    from app.interop import mcp_app
    c, k = world.client, world.keys["full"]
    r = await c.post("/api/v1/mcp", headers=legacy_headers(k), json=rpc("resources/list"))
    assert r.json()["result"]["resources"] == []  # no agent can make artifacts yet
    await _enable_artifacts(world)
    tools = (await c.post("/api/v1/mcp", headers=legacy_headers(k), json=rpc("tools/list"))).json()["result"]["tools"]
    by_title = {t["title"]: t for t in tools}
    assert by_title["Hỗ trợ Acme"]["_meta"] == {"ui": {"resourceUri": mcp_app.URI}, "ui/resourceUri": mcp_app.URI}
    assert "_meta" not in by_title["Researcher"]
    assert by_title["Get an agent run's result"]["_meta"]["ui"]["resourceUri"] == mcp_app.URI
    assert "artifacts" in by_title["Hỗ trợ Acme"]["outputSchema"]["properties"]

    init = (await c.post("/api/v1/mcp", headers=legacy_headers(k, version=None),
                         json=rpc("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                                 "clientInfo": {"name": "t", "version": "1"}}))).json()["result"]
    assert init["capabilities"]["resources"] == {"listChanged": False}
    res = (await c.post("/api/v1/mcp", headers=legacy_headers(k), json=rpc("resources/list"))).json()["result"]["resources"]
    assert [x["uri"] for x in res] == [mcp_app.URI] and res[0]["mimeType"] == "text/html;profile=mcp-app"
    read = (await c.post("/api/v1/mcp", headers=legacy_headers(k),
                         json=rpc("resources/read", {"uri": mcp_app.URI}))).json()["result"]["contents"][0]
    assert read["mimeType"] == "text/html;profile=mcp-app" and "ui/initialize" in read["text"]
    assert "__AGENTFORGE_CONFIG__" not in read["text"] and "/vendor/mermaid/mermaid.min.js" in read["text"]
    assert read["_meta"]["ui"]["csp"]["resourceDomains"] == ["http://localhost:3000"]
    bad = (await c.post("/api/v1/mcp", headers=legacy_headers(k),
                        json=rpc("resources/read", {"uri": "ui://other"}))).json()
    assert bad["error"]["code"] == -32002
    # Modern era: Mcp-Name must carry the uri.
    body, headers = modern("resources/read", {"uri": mcp_app.URI}, name=mcp_app.URI, key=k)
    assert (await c.post("/api/v1/mcp", headers=headers, json=body)).json()["result"]["contents"][0]["uri"] == mcp_app.URI


@pytest.mark.asyncio
async def test_mcp_apps_result_carries_artifacts(world, monkeypatch):
    from app.interop import common, mcp_app
    from app.models.artifact import Artifact
    await _enable_artifacts(world)
    inner = common.wait_for_run

    async def wait_and_make_artifacts(run_id, timeout, on_event=None):
        done = await inner(run_id, timeout, on_event)
        async with Session() as db:
            root = str(uuid.uuid4())
            chart = {"kind": "bar", "labels": ["Q1", "Q2"], "series": [{"name": "Rev", "values": [1, 2]}],
                     "unit": "USD", "x_label": "", "y_label": "", "stacked": False}
            db.add_all([
                Artifact(id=root, root_id=root, version=1, run_id=run_id, user_id=world.user.id, agent_id=world.support.id,
                         type="chart", title="Revenue", spec=chart, data_check={"status": "verified", "checked": 2, "grounded": 2, "missing": []}),
                Artifact(id=str(uuid.uuid4()), root_id=root, version=2, run_id=run_id, user_id=world.user.id,
                         agent_id=world.support.id, type="chart", title="Revenue", spec={**chart, "kind": "line"},
                         data_check={"status": "partial", "checked": 2, "grounded": 1, "missing": ["2"]}),
                Artifact(id=str(uuid.uuid4()), root_id=str(uuid.uuid4()), version=1, run_id=run_id, user_id=world.user.id,
                         agent_id=world.support.id, type="document", title="Notes",
                         spec={"markdown": "# Hi\n<script>alert(1)</script>\n![x](https://evil.test/p.png)\n[l](javascript:alert(1))"}),
            ])
            await db.commit()
        return done
    monkeypatch.setattr(common, "wait_for_run", wait_and_make_artifacts)

    c, k = world.client, world.keys["full"]
    tools = (await c.post("/api/v1/mcp", headers=legacy_headers(k), json=rpc("tools/list"))).json()["result"]["tools"]
    name = next(t["name"] for t in tools if t["title"] == "Hỗ trợ Acme")
    out = (await c.post("/api/v1/mcp", headers=legacy_headers(k),
                        json=rpc("tools/call", {"name": name, "arguments": {"task": "chart it"}}))).json()["result"]
    full = out["_meta"][mcp_app.META_KEY]
    assert [(a["type"], a["version"]) for a in full] == [("chart", 2), ("document", 1)]  # newest version per artifact
    assert full[0]["spec"]["kind"] == "line"
    doc = full[1]["spec"]["html"]
    # Raw HTML escaped, no image elements (a remote image would be a beacon), no javascript: links.
    assert "<script" not in doc and "&lt;script&gt;" in doc
    assert "<img" not in doc and 'href="javascript' not in doc
    summary = out["structuredContent"]["artifacts"]
    assert summary[0] == {"id": full[0]["id"], "type": "chart", "title": "Revenue", "version": 2,
                          "data_check": {"status": "partial", "checked": 2, "grounded": 1, "missing": ["2"]}}
    assert "spec" not in summary[0]  # chart data / HTML stay out of the model's context
    text = out["content"][0]["text"]
    assert "chart 'Revenue' — data check: 1 of 2 values NOT found" in text and "/runs/" in text


@pytest.mark.asyncio
async def test_structured_output_agent_lists_its_schema_and_returns_output(world):
    """An agent with an output schema: its MCP tool's outputSchema carries the
    schema under `output`; results carry the parsed answer (MCP structuredContent,
    A2A data part)."""
    from sqlalchemy import update
    from app.interop import a2a
    from app.models.agent import Agent
    from app.models.run import Run, RunStatus

    schema = {"type": "object", "properties": {"category": {"type": "string", "enum": ["billing", "other"]}},
              "required": ["category"]}
    async with Session() as db:
        await db.execute(update(Agent).where(Agent.name == "Researcher").values(output_schema=schema))
        await db.commit()
    c, k = world.client, world.keys["full"]
    tools = (await c.post("/api/v1/mcp", headers=legacy_headers(k), json=rpc("tools/list"))).json()["result"]["tools"]
    by_title = {t["title"]: t for t in tools}
    assert by_title["Researcher"]["outputSchema"]["properties"]["output"] == schema
    assert by_title["Hỗ trợ Acme"]["outputSchema"]["properties"]["output"] == {"type": "object"}

    run = Run(id="r-structured", agent_id="x", user_id="u", task="t", status=RunStatus.SUCCESS,
              result='{"category": "billing"}', output={"category": "billing"})
    parts = a2a._artifact(a2a._Shape("1.0"), run)["parts"]
    assert {"data": {"output": {"category": "billing"}}, "mediaType": "application/json"} in parts
