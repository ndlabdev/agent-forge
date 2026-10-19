"""Organization O4c (docs/ORG_PLAN.md §7.4 C, L5): an organization's prompts
are its own — everyone in it uses them, its owner and admins add and change
them; nobody who left changes one they made. On real Postgres; skipped unless
TEST_PG_URL is set."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import update

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


@pytest.fixture(autouse=True)
def quiet(w, monkeypatch):
    """No rate limiter (Redis), no cache (Redis)."""
    from app.core import rate_limit, response_cache
    app = w.client._transport.app
    for name in dir(rate_limit):
        if name.endswith("_rate_limit"):
            app.dependency_overrides[getattr(rate_limit, name)] = lambda: None

    async def nothing(*_a: Any, **_kw: Any) -> None:
        return None
    monkeypatch.setattr(response_cache, "cache_invalidate", nothing)


async def _role(w: World, org: str, who: int, role: str) -> None:
    from app.models.org_member import OrgMember
    async with w.factory() as db:
        await db.execute(update(OrgMember).where(OrgMember.org_id == org, OrgMember.user_id == w.users[who].id)
                         .values(role=role))
        await db.commit()


async def _prompt(w: World, who: int, share: bool = False, name: str | None = None) -> Any:
    w.as_user(who)
    return await w.client.post("/api/v1/prompt-templates", json={
        "name": name or f"p{who}{share}", "content": "Hello", "share_with_org": share})


async def test_a_new_prompt_is_yours_unless_an_owner_or_admin_gives_it_to_the_organization(w):
    org = await w.org(0, [1])
    mine = (await _prompt(w, 1)).json()["data"]
    assert mine["org_id"] is None  # with the organization selected
    r = await _prompt(w, 1, share=True)
    assert (r.status_code, r.json()["detail"]["code"]) == (403, "ORG_ADMIN_REQUIRED")
    theirs = (await _prompt(w, 0, share=True)).json()["data"]
    assert theirs["org_id"] == org and theirs["can_manage"] is True


async def test_everyone_uses_the_organizations_prompts_its_owner_and_admins_change_them(w):
    org = await w.org(0, [1, 2])
    await _role(w, org, 2, "viewer")
    pid = (await _prompt(w, 0, share=True)).json()["data"]["id"]
    for who in (1, 2):  # a member, a viewer: they see and use it
        w.as_user(who)
        listed = {p["id"]: p for p in (await w.client.get("/api/v1/prompt-templates")).json()["data"]}
        assert listed[pid]["can_manage"] is False
        d = (await w.client.get(f"/api/v1/prompt-templates/{pid}")).json()["data"]
        assert d["can_manage"] is False
        r = await w.client.post(f"/api/v1/prompt-templates/{pid}/render", json={"variables": {}})
        assert r.status_code == 200, r.text
        # … and don't change it.
        assert (await w.client.patch(f"/api/v1/prompt-templates/{pid}", json={"name": "x"})).status_code == 403
        r = await w.client.post(f"/api/v1/prompt-templates/{pid}/versions", json={"content": "Bye"})
        assert r.status_code == 403
        assert (await w.client.post(f"/api/v1/prompt-templates/{pid}/publish", json={})).status_code == 403
        assert (await w.client.delete(f"/api/v1/prompt-templates/{pid}")).status_code == 403
    await _role(w, org, 1, "admin")
    w.as_user(1)  # an admin, not who made it
    assert (await w.client.patch(f"/api/v1/prompt-templates/{pid}", json={"name": "renamed"})).status_code == 200
    assert (await w.client.post(f"/api/v1/prompt-templates/{pid}/versions", json={"content": "Bye"})).status_code == 201


async def test_who_left_no_longer_changes_a_prompt_they_made_for_it(w):
    org = await w.org(0, [1])
    await _role(w, org, 1, "admin")
    pid = (await _prompt(w, 1, share=True)).json()["data"]["id"]
    w.as_user(1)
    assert (await w.client.post("/api/v1/orgs/leave")).status_code == 200
    assert (await w.client.get(f"/api/v1/prompt-templates/{pid}")).status_code == 404
    assert (await w.client.patch(f"/api/v1/prompt-templates/{pid}", json={"name": "mine now"})).status_code == 404
    assert pid not in {p["id"] for p in (await w.client.get("/api/v1/prompt-templates")).json()["data"]}


async def test_a_copy_from_the_marketplace_is_yours(w):
    org = await w.org(0, [1])
    src = (await _prompt(w, 2, name="public one")).json()["data"]["id"]
    w.as_user(2)
    assert (await w.client.post(f"/api/v1/prompt-templates/{src}/publish", json={})).status_code == 200
    w.as_user(1)  # with the organization selected
    r = await w.client.post(f"/api/v1/marketplace/prompts/{src}/clone")
    assert r.status_code == 201, r.text
    assert r.json()["data"]["org_id"] is None and org
