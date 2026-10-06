"""HTTP metrics and request logs: route templates as labels (bounded, no
ids / tokens), credentials masked in logs, unmatched paths share one label."""

from __future__ import annotations

import logging

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

TOKEN = "dWSuIC-bVyxs_xm-lIcDKiqGcoiWikzK2d62Tx9crp8"


@pytest_asyncio.fixture
async def client():
    import app.api.v1  # noqa: F401 — registers every model's table
    from app import create_app
    from app.core.database import Base, get_db

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(lambda c: Base.metadata.create_all(c, checkfirst=True))
    sessions = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    app = create_app()

    async def _db():
        async with sessions() as s:
            yield s
    app.dependency_overrides[get_db] = _db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        yield c
    await engine.dispose()


def _series(name: str) -> list[dict]:
    from prometheus_client import REGISTRY
    return [s.labels for m in REGISTRY.collect() if m.name == name for s in m.samples]


@pytest.mark.asyncio
async def test_secret_path_params_stay_out_of_metrics_and_logs(client, caplog):
    with caplog.at_level(logging.INFO, logger="app"):
        await client.post(f"/api/v1/webhooks/{TOKEN}/trigger", json={"task": "x"})
    paths = {s["path"] for s in _series("http_requests")}
    assert "/api/v1/webhooks/{token}/trigger" in paths
    assert not any(TOKEN in p for p in paths)
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert "/api/v1/webhooks/***/trigger" in logged and TOKEN not in logged


@pytest.mark.asyncio
async def test_ids_become_route_params(client):
    await client.get("/api/v1/runs/6ac0dfc0-1111-4222-8333-444455556666")
    paths = {s["path"] for s in _series("http_requests")}
    assert "/api/v1/runs/{run_id}" in paths
    assert not any("6ac0dfc0" in p for p in paths)


@pytest.mark.asyncio
async def test_unmatched_paths_share_one_label(client):
    before = len({s["path"] for s in _series("http_requests")})
    for i in range(20):  # a scanner probing random paths
        await client.get(f"/api/v1/does-not-exist-{i}/{TOKEN}")
    paths = {s["path"] for s in _series("http_requests")}
    assert "unmatched" in paths and len(paths) <= before + 1
    assert not any(TOKEN in p for p in paths)
