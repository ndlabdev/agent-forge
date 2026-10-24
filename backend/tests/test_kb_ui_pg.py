"""Knowledge Bases — what the new screens stand on (docs/KNOWLEDGE_BASES_UI_PLAN.md),
on real Postgres: deleting a KB agents use (Q2); trying a search; a
document's passages; processing again and replacing a file; who uses a KB;
counts by status. Skipped unless TEST_PG_URL."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from tests.test_org_kb_pg import quiet  # noqa: F401 — fixture
from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


async def _kb(w: World, who: int = 0, share: bool = False, name: str = "Help") -> str:
    w.as_user(who)
    r = await w.client.post("/api/v1/knowledge-bases", json={"name": name, "share_with_org": share})
    assert r.status_code == 201, r.text
    return r.json()["data"]["id"]


async def _attach(w: World, agent_id: str, kb_ids: list[str], who: int = 0) -> None:
    w.as_user(who)
    r = await w.client.put(f"/api/v1/agents/{agent_id}/knowledge-bases", json={"kb_ids": kb_ids})
    assert r.status_code == 200, r.text


async def _named_agent(w: World, owner: int, name: str, org: str | None = None) -> str:
    from sqlalchemy import update

    from app.models.agent import Agent
    aid = await w.agent(owner, org)
    async with w.factory() as db:
        await db.execute(update(Agent).where(Agent.id == aid).values(name=name))
        await db.commit()
    return aid


# ── KB0: deleting a KB agents use ────────────────────────────


async def test_deleting_a_kb_agents_use_is_refused_unless_it_comes_off_them(w):
    from app.models.agent_knowledge_base import AgentKnowledgeBase
    from app.models.knowledge_base import KnowledgeBase
    from app.models.notification import Notification
    org = await w.org(0, [1])
    kb = await _kb(w, 0, share=True)
    a1 = await _named_agent(w, 1, "Member's bot", org)
    a2 = await _named_agent(w, 0, "Owner's bot", org)
    await _attach(w, a1, [kb], 0)
    await _attach(w, a2, [kb], 0)
    w.as_user(0)
    r = await w.client.delete(f"/api/v1/knowledge-bases/{kb}")
    assert r.status_code == 409
    d = r.json()["detail"]
    assert (d["code"], d["agents"], sorted(d["names"])) == ("KB_IN_USE", 2, ["Member's bot", "Owner's bot"])
    async with w.factory() as db:
        assert (await db.get(KnowledgeBase, kb)).is_active is True
    assert (await w.client.delete(f"/api/v1/knowledge-bases/{kb}", params={"detach": "true"})).status_code == 204
    async with w.factory() as db:
        assert (await db.get(KnowledgeBase, kb)).is_active is False
        assert (await db.execute(select(AgentKnowledgeBase).where(AgentKnowledgeBase.kb_id == kb))).all() == []
        told = (await db.execute(select(Notification.user_id, Notification.agent_id).where(
            Notification.event == "kb_removed"))).all()
    # the member who manages their agent hears; the one who deleted it doesn't
    assert told == [(w.users[1].id, a1)]


async def test_a_kb_no_agent_uses_is_deleted_at_once(w):
    kb = await _kb(w, 0)
    w.as_user(0)
    assert (await w.client.delete(f"/api/v1/knowledge-bases/{kb}")).status_code == 204


async def test_a_deleted_agent_doesnt_keep_a_kb_alive(w):
    from sqlalchemy import update

    from app.models.agent import Agent
    kb = await _kb(w, 0)
    aid = await _named_agent(w, 0, "Gone")
    await _attach(w, aid, [kb])
    async with w.factory() as db:
        await db.execute(update(Agent).where(Agent.id == aid).values(is_active=False))
        await db.commit()
    w.as_user(0)
    assert (await w.client.delete(f"/api/v1/knowledge-bases/{kb}")).status_code == 204
