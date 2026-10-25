"""The HTTP middleware's contract (docs/perf/api-cpu.md, M1–M10): request id,
body size limit, security headers, unhandled errors, streaming, websockets
and gzip — the same behaviour whatever the middleware is built from."""

from __future__ import annotations

import asyncio
import logging

import pytest
import pytest_asyncio
from fastapi import WebSocket
from fastapi.responses import StreamingResponse
from httpx import ASGITransport, AsyncClient


def _app():
    from app import create_app
    from app.core.logging_config import request_id_var

    app = create_app()

    async def rid():
        return {"rid": request_id_var.get()}

    async def boom():
        raise RuntimeError("secret detail")

    async def big():
        return {"text": "x" * 5000}

    async def stream():
        async def gen():
            yield b"first\n"
            await asyncio.sleep(0.05)
            app.state.stream_resumed = True  # past the first chunk
            yield b"second\n"
        return StreamingResponse(gen(), media_type="text/plain")

    async def ws(websocket: WebSocket):
        await websocket.accept()
        await websocket.send_text("hi")
        await websocket.close()

    app.add_api_route("/api/v1/_t/rid", rid)
    app.add_api_route("/api/v1/_t/boom", boom)
    app.add_api_route("/api/v1/_t/big", big)
    app.add_api_route("/api/v1/_t/stream", stream)
    app.add_api_route("/api/v1/widget/_t/rid", rid)
    app.add_api_route("/api/v1/widget/_t/config", rid)
    app.add_api_route("/api/v1/widget/embed/_t", rid)
    app.add_api_websocket_route("/api/v1/_t/ws", ws)
    return app


@pytest_asyncio.fixture
async def app():
    return _app()


@pytest_asyncio.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t") as c:
        yield c


# ── M1 / M2: request id ──────────────────────────────────────


@pytest.mark.asyncio
async def test_request_id_generated_and_visible_to_the_endpoint(client):
    r = await client.get("/api/v1/_t/rid")
    rid = r.headers["x-request-id"]
    assert len(rid) == 12 and r.json()["rid"] == rid


@pytest.mark.asyncio
async def test_request_id_propagated_capped_or_replaced(client):
    r = await client.get("/api/v1/_t/rid", headers={"X-Request-ID": "abc-123"})
    assert r.headers["x-request-id"] == "abc-123" == r.json()["rid"]
    r = await client.get("/api/v1/_t/rid", headers={"X-Request-ID": "a" * 100})
    assert r.headers["x-request-id"] == "a" * 64
    r = await client.get("/api/v1/_t/rid", headers={"X-Request-ID": "a" * 200})
    assert len(r.headers["x-request-id"]) == 12


@pytest.mark.asyncio
async def test_request_id_reset_after_the_request(client):
    from app.core.logging_config import request_id_var
    before = request_id_var.get()
    await client.get("/api/v1/_t/rid")
    assert request_id_var.get() == before


# ── M3 / M4: metrics + logs ─────────────────────────────────


def _count(path: str, status: str) -> float:
    from prometheus_client import REGISTRY
    return sum(s.value for m in REGISTRY.collect() if m.name == "http_requests"
               for s in m.samples if s.name.endswith("_total")
               and s.labels.get("path") == path and s.labels.get("status") == status)


@pytest.mark.asyncio
async def test_request_counted_by_route_and_logged(client, caplog):
    before = _count("/api/v1/_t/rid", "200")
    with caplog.at_level(logging.INFO, logger="app"):
        await client.get("/api/v1/_t/rid")
    assert _count("/api/v1/_t/rid", "200") == before + 1
    assert any(r.getMessage().startswith("GET /api/v1/_t/rid 200 ") for r in caplog.records)


@pytest.mark.asyncio
async def test_health_not_logged(client, caplog):
    with caplog.at_level(logging.INFO, logger="app"):
        await client.get("/api/health")
    assert not any("/api/health" in r.getMessage() for r in caplog.records)


# ── M5: body size limit ─────────────────────────────────────


@pytest.mark.asyncio
async def test_body_over_limit_rejected_before_reading(client):
    r = await client.post("/api/v1/_t/rid", content=b"x", headers={"Content-Length": str(10 * 1024 * 1024 + 1)})
    assert r.status_code == 413 and r.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
    assert r.headers["x-frame-options"] == "DENY"  # security headers on errors too


@pytest.mark.asyncio
async def test_invalid_content_length(client):
    r = await client.post("/api/v1/_t/rid", content=b"x", headers={"Content-Length": "abc"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_CONTENT_LENGTH"


# ── M6: security headers ────────────────────────────────────


@pytest.mark.asyncio
async def test_default_security_headers(client):
    r = await client.get("/api/v1/_t/rid")
    h = r.headers
    assert h["x-frame-options"] == "DENY"
    assert h["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"
    assert h["x-content-type-options"] == "nosniff"
    assert h["referrer-policy"] == "strict-origin-when-cross-origin"
    assert h["permissions-policy"] == "camera=(), microphone=(), geolocation=()"
    assert "strict-transport-security" not in h  # not production


@pytest.mark.asyncio
async def test_the_widget_embed_page_sets_its_own_framing(client):
    # The page's frame-ancestors are the widget's domains, set by its route —
    # the middleware adds no CSP that would override them, and no X-Frame-Options.
    r = await client.get("/api/v1/widget/embed/_t")
    assert "content-security-policy" not in r.headers and "x-frame-options" not in r.headers


@pytest.mark.asyncio
async def test_only_the_widget_config_answers_other_sites(client):
    # embed.js reads the public look from the customer's page...
    r = await client.get("/api/v1/widget/_t/config", headers={"Origin": "https://shop.example"})
    assert r.headers["access-control-allow-origin"] == "https://shop.example"
    assert "Origin" in r.headers["vary"]
    # ...while the chat and the rest answer the embed page only (no CORS).
    r = await client.get("/api/v1/widget/_t/rid", headers={"Origin": "https://shop.example"})
    assert "access-control-allow-origin" not in r.headers
    r = await client.get("/api/v1/_t/rid", headers={"Origin": "https://shop.example"})
    assert r.headers.get("access-control-allow-origin") != "https://shop.example"


@pytest.mark.asyncio
async def test_hsts_in_production(monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "APP_ENV", "production")
    async with AsyncClient(transport=ASGITransport(app=_app()), base_url="http://t") as c:
        r = await c.get("/api/v1/_t/rid")
    assert r.headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"


@pytest.mark.asyncio
async def test_headers_not_duplicated(client):
    r = await client.get("/api/v1/_t/rid")
    for name in ("x-request-id", "x-frame-options", "content-security-policy", "x-content-type-options"):
        assert len(r.headers.get_list(name)) == 1


# ── M7: unhandled errors ────────────────────────────────────


@pytest.mark.asyncio
async def test_unhandled_error_is_a_generic_500(client, caplog):
    before = _count("/api/v1/_t/boom", "500")
    with caplog.at_level(logging.ERROR):
        r = await client.get("/api/v1/_t/boom")
    assert r.status_code == 500
    body = r.json()
    assert body["error"]["code"] == "INTERNAL_ERROR" and "secret detail" not in r.text
    assert _count("/api/v1/_t/boom", "500") == before + 1
    assert any(r.exc_info for r in caplog.records)  # the traceback is logged


# ── M8 / M9 / M10: streaming, websockets, gzip ──────────────


@pytest.mark.asyncio
async def test_streaming_is_not_buffered(app):
    # At the ASGI level: httpx's ASGITransport collects the whole body first.
    sent: list[tuple[bool, dict]] = []
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET",
             "scheme": "http", "path": "/api/v1/_t/stream", "raw_path": b"/api/v1/_t/stream",
             "root_path": "", "query_string": b"", "headers": [(b"host", b"t")],
             "client": ("127.0.0.1", 1), "server": ("t", 80)}

    got_body = False

    async def receive():  # like a server: the body once, then nothing until the client leaves
        nonlocal got_body
        if not got_body:
            got_body = True
            return {"type": "http.request", "body": b"", "more_body": False}
        await asyncio.Event().wait()

    async def send(message):
        # Was the generator already past its first chunk when this was sent?
        sent.append((getattr(app.state, "stream_resumed", False), message))
    await app(scope, receive, send)
    start = next(m for _, m in sent if m["type"] == "http.response.start")
    bodies = [(resumed, m.get("body", b"")) for resumed, m in sent if m["type"] == "http.response.body" and m.get("body")]
    assert bodies[0] == (False, b"first\n")  # sent on its own, before the rest was produced
    assert b"".join(b for _, b in bodies) == b"first\nsecond\n"
    assert (b"x-frame-options", b"DENY") in start["headers"]


def test_websocket_passes_through(app):
    from starlette.testclient import TestClient
    with TestClient(app) as tc, tc.websocket_connect("/api/v1/_t/ws") as ws:
        assert ws.receive_text() == "hi"


@pytest.mark.asyncio
async def test_large_responses_are_gzipped(client):
    r = await client.get("/api/v1/_t/big", headers={"Accept-Encoding": "gzip"})
    assert r.headers["content-encoding"] == "gzip" and r.json()["text"] == "x" * 5000
    r = await client.get("/api/v1/_t/rid", headers={"Accept-Encoding": "gzip"})
    assert "content-encoding" not in r.headers  # small: not compressed


# ── M11: Sentry — one ASGI layer, errors still reported ─────


@pytest.fixture
def sentry_events(monkeypatch):
    """Sentry on (through init_sentry) with an in-memory transport."""
    import sentry_sdk
    from sentry_sdk.envelope import Envelope
    from sentry_sdk.transport import Transport

    from app.config import get_settings
    from app.core import sentry as sentry_mod

    captured: list[dict] = []

    class _Mem(Transport):
        def capture_envelope(self, envelope: Envelope) -> None:
            for item in envelope.items:
                if item.type in ("event", "transaction"):
                    captured.append(item.payload.json)

    real_init = sentry_sdk.init
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: real_init(**{**kw, "transport": _Mem}))
    monkeypatch.setattr(get_settings(), "SENTRY_DSN", "https://key@o0.ingest.sentry.io/0")
    monkeypatch.setattr(get_settings(), "SENTRY_TRACES_SAMPLE_RATE", 1.0)
    sentry_mod.init_sentry("api")
    yield captured
    real_init()  # off again: no DSN


@pytest.mark.asyncio
async def test_sentry_reports_errors_and_names_transactions(sentry_events):
    import sentry_sdk
    from sentry_sdk.integrations.starlette import StarletteIntegration

    assert sentry_sdk.get_client().get_integration(StarletteIntegration) is None  # no per-middleware patching
    app = _app()

    async def item(item_id: str):
        return {"id": item_id}

    async def unavailable():
        from fastapi import HTTPException
        raise HTTPException(status_code=503, detail="provider down")
    app.add_api_route("/api/v1/_t/item/{item_id}", item)
    app.add_api_route("/api/v1/_t/unavailable", unavailable)
    async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://t") as c:
        await c.get("/api/v1/_t/item/6ac0dfc0-1111", headers={"Authorization": "Bearer secret-jwt"})
        await c.get("/api/v1/_t/boom", headers={"Authorization": "Bearer secret-jwt"})
        await c.get("/api/v1/_t/unavailable")
        await c.get("/api/v1/does-not-exist")
    sentry_sdk.flush()

    errors = [e for e in sentry_events if e.get("type") != "transaction"]
    txs = [e for e in sentry_events if e.get("type") == "transaction"]
    boom = [e for e in errors if any(v.get("value") == "secret detail" for v in e.get("exception", {}).get("values", []))]
    assert len(boom) == 1 and boom[0]["exception"]["values"][-1]["stacktrace"]["frames"]  # with its traceback
    assert boom[0]["request"]["method"] == "GET" and "/api/v1/_t/boom" in boom[0]["request"]["url"]
    assert boom[0]["request"]["headers"].get("Authorization") in (None, "[Filtered]")
    assert any((e.get("logentry") or {}).get("formatted", "").startswith("HTTP 503 on GET") for e in errors)
    assert not any("does-not-exist" in str(e) for e in errors)  # a 404 is not an error
    names = {t["transaction"] for t in txs}
    assert "GET /api/v1/_t/item/{item_id}" in names
    assert not any("6ac0dfc0" in n for n in names)


@pytest.mark.asyncio
async def test_the_app_lets_its_pages_read_how_long_a_429_says_to_wait():
    # The frontend is another origin: without exposing it, the browser hides
    # Retry-After and every retry falls back to a guess.
    from httpx import ASGITransport, AsyncClient

    from app import create_app
    from app.config import get_settings
    origin = get_settings().ALLOWED_ORIGINS[0]
    async with AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://t") as c:
        r = await c.get("/health", headers={"Origin": origin})
    assert r.headers["access-control-allow-origin"] == origin
    assert "retry-after" in r.headers["access-control-expose-headers"].lower()
