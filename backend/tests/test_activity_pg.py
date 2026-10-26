"""The Activity page (docs/ACTIVITY_PLAN.md), on real Postgres: it follows the
space selected in the app — an organization's changes for its members, your
own changes in your own space, never someone else's. Skipped unless
TEST_PG_URL."""

from __future__ import annotations

import pytest

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


async def _record(w: World, who: int, org_id: str | None, event: str = "agent.created", **kw) -> None:
    from app.utils.activity import record_activity
    async with w.factory() as db:
        await record_activity(db, org_id=org_id, actor_id=w.users[who].id, event_type=event,
                              target_type=kw.pop("target_type", "agent"), summary=kw.pop("summary", event), **kw)
        await db.commit()


async def _feed(w: World, **params) -> list[dict]:
    r = await w.client.get("/api/v1/org-activities", params=params)
    assert r.status_code == 200, r.text
    return r.json()["data"]


async def test_your_own_space_shows_your_own_changes_not_a_400(w):
    org = await w.org(0, [1])
    await _record(w, 2, None, summary="mine")
    await _record(w, 1, None, summary="someone else's own")
    await _record(w, 1, org, summary="the team's")
    w.as_user(2)                                           # in no organization
    assert [a["summary"] for a in await _feed(w)] == ["mine"]


async def test_an_organization_shows_its_members_changes_and_not_their_own(w):
    org = await w.org(0, [1])
    await _record(w, 1, org, summary="team 1")
    await _record(w, 0, org, summary="team 0")
    await _record(w, 0, None, summary="owner's own")
    other = await w.org(2, [])
    await _record(w, 2, other, summary="another org")
    w.as_user(1)
    got = await _feed(w)
    assert [a["summary"] for a in got] == ["team 0", "team 1"]
    assert got[0]["actor_name"] == "u0"


async def test_an_agent_line_says_which_agent_and_the_text_fits_its_columns(w):
    aid = await w.agent(2)
    await _record(w, 2, None, target_id=aid, target_name="n" * 300, summary="s" * 600)
    w.as_user(2)
    (a,) = await _feed(w)
    assert (a["agent_id"], len(a["target_name"]), len(a["summary"])) == (aid, 200, 500)
