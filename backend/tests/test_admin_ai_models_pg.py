"""Admin → AI Models lists the models in use apart from the unpriced ones the
catalog poll adds (needs_pricing). Skipped unless TEST_PG_URL."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import delete

from tests.test_webhooks_pg import PG_URL, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


async def test_the_list_keeps_unpriced_models_apart(w):
    from app.models.ai_model import AIModel
    tag = uuid.uuid4().hex[:6]
    unpriced = f"poll-{tag}"
    async with w.factory() as db:
        db.add(AIModel(model_id=unpriced, display_name=unpriced, provider="openai", is_active=False, needs_pricing=True))
        await db.commit()
    w.users[2].is_admin = True
    w.as_user(2)
    try:
        async def ids(**params) -> set[str]:
            r = await w.client.get("/api/v1/admin/ai-models", params={"limit": 100, **params})
            assert r.status_code == 200, r.text
            return {m["model_id"] for m in r.json()["data"]}
        in_use = await ids(is_active=True, needs_pricing=False)
        assert unpriced not in in_use and "claude-haiku-5-5" in in_use and "claude-haiku-4-5-20251001" not in in_use
        assert unpriced in await ids(needs_pricing=True, search=tag)
        off = await ids(is_active=False, needs_pricing=False)
        assert unpriced not in off and "claude-haiku-4-5-20251001" in off
    finally:
        w.users[2].is_admin = False
        async with w.factory() as db:
            await db.execute(delete(AIModel).where(AIModel.model_id == unpriced))
            await db.commit()
