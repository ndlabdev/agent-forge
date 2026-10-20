"""The old marketplace is gone (docs/MARKETPLACE_PLAN.md MK1): its routes, and
publishing an agent or a prompt. What was published before stays in the
database, shown nowhere; an agent can still be set back to private. Skipped unless TEST_PG_URL is set."""

from __future__ import annotations

import pytest
from sqlalchemy import update

from tests.test_webhooks_pg import PG_URL, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


@pytest.mark.parametrize("method, path", [
    ("GET", "/api/v1/marketplace"),
    ("GET", "/api/v1/marketplace/some-id"),
    ("POST", "/api/v1/marketplace/some-id/clone"),
    ("GET", "/api/v1/marketplace/some-id/reviews"),
    ("POST", "/api/v1/marketplace/some-id/reviews"),
    ("GET", "/api/v1/marketplace/prompts"),
    ("POST", "/api/v1/marketplace/prompts/some-id/clone"),
    ("GET", "/api/v1/templates"),
    ("POST", "/api/v1/templates/some-id/clone"),
    ("POST", "/api/v1/prompt-templates/some-id/publish"),
    ("POST", "/api/v1/prompt-templates/some-id/unpublish"),
])
async def test_the_old_marketplace_routes_are_gone(w, method, path):
    assert (await w.client.request(method, path, json={})).status_code in (404, 405)


async def test_an_agent_is_never_published_but_can_be_taken_off(w):
    from app.models.agent import Agent
    created = (await w.client.post("/api/v1/agents", json={"name": "A", "system_prompt": "s", "is_public": True})).json()
    assert created["data"]["is_public"] is False
    r = await w.client.put(f"/api/v1/agents/{created['data']['id']}", json={"is_public": True})
    assert (r.status_code, r.json()["detail"]["code"]) == (400, "PUBLISHING_CLOSED")

    legacy = await w.agent()
    async with w.factory() as db:
        await db.execute(update(Agent).where(Agent.id == legacy).values(is_public=True))
        await db.commit()
    r = await w.client.put(f"/api/v1/agents/{legacy}", json={"is_public": False})
    assert r.status_code == 200 and r.json()["data"]["is_public"] is False
