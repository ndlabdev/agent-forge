"""Organization O4b (docs/ORG_PLAN.md F18, §7.4 C): an organization's knowledge
bases are its own — its owner and admins add to them, its members use them
in its agents, a run reads only those of its agent's scope. On real Postgres;
skipped unless TEST_PG_URL is set."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import select, update

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


@pytest.fixture(autouse=True)
def quiet(w, monkeypatch, tmp_path):
    """No rate limiter (Redis), no document processing (Celery); uploads in a temporary folder."""
    from app.core import rate_limit
    from app.workers import tasks
    app = w.client._transport.app
    for name in dir(rate_limit):
        if name.endswith("_rate_limit"):
            app.dependency_overrides[getattr(rate_limit, name)] = lambda: None
    monkeypatch.setattr(tasks.process_kb_document_task, "delay", lambda *_a, **_kw: None)
    from app.api.v1 import knowledge_bases

    async def no_limit(*_a: Any, **_kw: Any) -> None:
        return None
    monkeypatch.setattr(knowledge_bases, "check_rate_limit", no_limit)
    from app.core import kb_meter

    async def nothing_used(*_a: Any) -> int:
        return 0

    async def fits(*_a: Any) -> bool:
        return True
    monkeypatch.setattr(kb_meter, "used_today", nothing_used)
    monkeypatch.setattr(kb_meter, "reserve", fits)
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(tmp_path))


async def _role(w: World, org: str, who: int, role: str) -> None:
    from app.models.org_member import OrgMember
    async with w.factory() as db:
        await db.execute(update(OrgMember).where(OrgMember.org_id == org, OrgMember.user_id == w.users[who].id)
                         .values(role=role))
        await db.commit()


async def _kb(w: World, who: int, share: bool = False) -> Any:
    w.as_user(who)
    return await w.client.post("/api/v1/knowledge-bases", json={"name": f"kb{who}", "share_with_org": share})


async def test_a_new_kb_is_yours_unless_an_owner_or_admin_gives_it_to_the_organization(w):
    org = await w.org(0, [1])
    mine = (await _kb(w, 1)).json()["data"]
    assert (mine["org_id"], mine["scope"], mine["can_manage"]) == (None, "personal", True)  # the organization selected
    r = await _kb(w, 1, share=True)
    assert (r.status_code, r.json()["detail"]["code"]) == (403, "ORG_ADMIN_REQUIRED")
    theirs = (await _kb(w, 0, share=True)).json()["data"]
    assert (theirs["org_id"], theirs["scope"]) == (org, "org")


async def test_members_use_the_organizations_kbs_its_owner_and_admins_change_them(w):
    org = await w.org(0, [1, 2])
    await _role(w, org, 2, "viewer")
    kb = (await _kb(w, 0, share=True)).json()["data"]["id"]
    w.as_user(1)
    listed = {k["id"]: k for k in (await w.client.get("/api/v1/knowledge-bases")).json()["data"]}
    assert listed[kb]["can_manage"] is False
    assert (await w.client.get(f"/api/v1/knowledge-bases/{kb}/documents")).status_code == 200
    assert (await w.client.put(f"/api/v1/knowledge-bases/{kb}", json={"name": "x"})).status_code == 403
    r = await w.client.post(f"/api/v1/knowledge-bases/{kb}/documents", files={"file": ("a.txt", b"hello", "text/plain")})
    assert r.status_code == 403
    assert (await w.client.delete(f"/api/v1/knowledge-bases/{kb}")).status_code == 403
    w.as_user(2)  # a viewer doesn't build agents: not listed, not opened
    assert kb not in {k["id"] for k in (await w.client.get("/api/v1/knowledge-bases")).json()["data"]}
    assert (await w.client.get(f"/api/v1/knowledge-bases/{kb}")).status_code == 404
    await _role(w, org, 1, "admin")
    w.as_user(1)  # an admin, not who made it
    r = await w.client.post(f"/api/v1/knowledge-bases/{kb}/documents", files={"file": ("a.txt", b"hello", "text/plain")})
    assert r.status_code == 201, r.text
    # Its files stay in one place — its maker's — whoever adds to it.
    from app.models.kb_document import KBDocument
    async with w.factory() as db:
        path = (await db.execute(select(KBDocument.storage_path).where(KBDocument.kb_id == kb))).scalar_one()
    assert path.startswith(f"{w.users[0].id}/kb/{kb}/")
    from pathlib import Path
    from app.config import get_settings
    assert (Path(get_settings().UPLOAD_DIR) / path).is_file()  # and the file is where it says


async def test_an_agent_gets_only_the_kbs_of_its_scope(w):
    org = await w.org(0, [1])
    org_agent = await w.agent(owner=0, org_id=org)
    from app.models.agent_assignment import AgentAssignment
    async with w.factory() as db:
        db.add(AgentAssignment(org_id=org, agent_id=org_agent, user_id=w.users[1].id, level="manage"))
        await db.commit()
    personal_agent = await w.agent(owner=1)
    org_kb = (await _kb(w, 0, share=True)).json()["data"]["id"]
    member_kb = (await _kb(w, 1)).json()["data"]["id"]
    w.as_user(1)
    put = lambda agent, ids: w.client.put(f"/api/v1/agents/{agent}/knowledge-bases", json={"kb_ids": ids})  # noqa: E731
    assert (await put(org_agent, [org_kb])).status_code == 200  # a member uses the organization's
    # Never someone's personal documents in an agent others run …
    assert (await put(org_agent, [member_kb])).json()["detail"]["code"] == "INVALID_KB_IDS"
    # … nor the organization's in a personal agent.
    assert (await put(personal_agent, [org_kb])).json()["detail"]["code"] == "INVALID_KB_IDS"
    assert (await put(personal_agent, [member_kb])).status_code == 200


async def test_a_run_reads_only_the_kbs_of_its_agents_scope(w):
    """An attachment from before the rule, of another scope, is not read."""
    from app.core.org_scope import usable_kbs_of
    from app.models.agent import Agent
    from app.models.agent_knowledge_base import AgentKnowledgeBase
    org = await w.org(0, [1])
    org_agent = await w.agent(owner=0, org_id=org)
    org_kb = (await _kb(w, 0, share=True)).json()["data"]["id"]
    member_kb = (await _kb(w, 1)).json()["data"]["id"]
    async with w.factory() as db:
        db.add_all([AgentKnowledgeBase(agent_id=org_agent, kb_id=org_kb),
                    AgentKnowledgeBase(agent_id=org_agent, kb_id=member_kb)])  # as could be done before
        await db.commit()
        agent = await db.get(Agent, org_agent)
        read = set((await db.execute(usable_kbs_of(agent))).scalars().all())
    assert read == {org_kb}
    w.as_user(0)
    shown = {k["id"]: k["in_use"] for k in (await w.client.get(f"/api/v1/agents/{org_agent}/knowledge-bases")).json()["data"]}
    assert shown == {org_kb: True, member_kb: False}


async def test_who_made_an_organizations_kb_by_mistake_takes_it_back(w):
    from app.models.agent_knowledge_base import AgentKnowledgeBase
    org = await w.org(0, [1])
    await _role(w, org, 1, "admin")
    org_agent = await w.agent(owner=0, org_id=org)
    kb = (await _kb(w, 1, share=True)).json()["data"]["id"]
    async with w.factory() as db:
        db.add(AgentKnowledgeBase(agent_id=org_agent, kb_id=kb))
        await db.commit()
    w.as_user(0)  # the owner, who didn't make it
    assert (await w.client.post(f"/api/v1/knowledge-bases/{kb}/make-personal")).status_code == 400
    w.as_user(1)
    r = await w.client.post(f"/api/v1/knowledge-bases/{kb}/make-personal")
    assert r.status_code == 200 and r.json()["data"]["scope"] == "personal"
    async with w.factory() as db:  # the organization's agent no longer has it
        assert not (await db.execute(select(AgentKnowledgeBase).where(AgentKnowledgeBase.kb_id == kb))).scalars().all()
