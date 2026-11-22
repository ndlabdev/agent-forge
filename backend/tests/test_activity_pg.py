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


# ── What is recorded (AC1) ──────────────────────────────────


@pytest.fixture(autouse=True)
def open_limits(w, monkeypatch):
    """The rate limiters need Redis."""
    from app.api.v1 import agents as agents_api
    from app.api.v1 import schedules as schedules_api
    from app.core import rate_limit
    app = w.client._transport.app
    for name in dir(rate_limit):
        if name.endswith("_rate_limit"):
            app.dependency_overrides[getattr(rate_limit, name)] = lambda: None

    async def nothing(*_a, **_kw) -> None:
        return None
    monkeypatch.setattr(agents_api, "check_rate_limit", nothing)
    monkeypatch.setattr(schedules_api, "check_rate_limit", nothing)


async def _lines(w: World, **where) -> list:
    """Activity lines, oldest first."""
    from sqlalchemy import select

    from app.models.activity import Activity
    async with w.factory() as db:
        q = select(Activity).order_by(Activity.created_at, Activity.id)
        for k, v in where.items():
            q = q.where(getattr(Activity, k) == v)
        return list((await db.execute(q)).scalars())


async def test_an_agent_made_saved_trashed_restored_and_deleted_in_your_own_space(w):
    w.as_user(2)
    r = await w.client.post("/api/v1/agents", json={"name": "Drafter", "system_prompt": "be brief"})
    assert r.status_code == 201, r.text
    aid = r.json()["data"]["id"]
    assert (await w.client.put(f"/api/v1/agents/{aid}", json={"name": "Drafter"})).status_code == 200  # nothing changed
    assert (await w.client.put(f"/api/v1/agents/{aid}", json={"system_prompt": "be kind", "name": "Writer"})).status_code == 200
    assert (await w.client.post(f"/api/v1/agents/{aid}/duplicate")).status_code == 201
    assert (await w.client.delete(f"/api/v1/agents/{aid}")).status_code == 204
    assert (await w.client.post(f"/api/v1/agents/{aid}/restore")).status_code == 200
    assert (await w.client.delete(f"/api/v1/agents/{aid}", params={"now": True})).status_code == 204
    got = await _lines(w, actor_id=w.users[2].id)
    assert [(a.event_type, a.target_name) for a in got] == [
        ("agent.created", "Drafter"), ("agent.updated", "Writer"), ("agent.created", "Writer (copy)"),
        ("agent.trashed", "Writer"), ("agent.restored", "Writer"), ("agent.purged", "Writer")]
    assert all(a.org_id is None for a in got)
    assert got[1].metadata_ == {"version": 2, "changed": ["name", "system_prompt"]}
    assert got[1].agent_id == aid and got[2].metadata_["via"] == "duplicate"


async def test_an_organizations_agent_is_on_its_page_not_its_makers_own(w):
    org = await w.org(0, [1])
    w.as_user(1)
    r = await w.client.post("/api/v1/agents", json={"name": "Team bot", "system_prompt": "s", "org_agent": True})
    assert r.status_code == 201, r.text
    (line,) = await _lines(w, actor_id=w.users[1].id)
    assert (line.event_type, line.org_id) == ("agent.created", org)
    w.as_user(0)
    assert [a["summary"] for a in await _feed(w)] == ["created agent Team bot"]
    w.as_user(1)
    assert await w.client.post("/api/v1/orgs/deselect") is not None
    assert await _feed(w) == []                           # not in their own space


async def test_runs_make_no_lines(w):
    aid = await w.agent(0)
    w.as_user(0)
    r = await w.client.post(f"/api/v1/agents/{aid}/run", json={"task": "hi"})
    assert r.status_code == 201, r.text
    assert await _lines(w, actor_id=w.users[0].id) == []


async def test_a_secret_is_named_never_its_value(w):
    org = await w.org(0, [])
    w.as_user(0)
    for body in ({"name": "MINE", "value": "s3cr3t-value"},
                 {"name": "TEAM", "value": "t3am-value", "share_with_org": True}):
        r = await w.client.post("/api/v1/secrets", json=body)
        assert r.status_code == 201, r.text
    got = await _lines(w, actor_id=w.users[0].id, event_type="secret.created")
    assert {(a.target_name, a.org_id) for a in got} == {("MINE", None), ("TEAM", org)}
    assert not any("value" in repr((a.summary, a.metadata_)) for a in got)


async def test_a_knowledge_base_and_a_document_that_failed(w, monkeypatch):
    from app.workers import tasks
    from tests.test_kb_ui_pg import _doc, _kb
    monkeypatch.setattr(tasks.infra, "_get_session_factory", lambda: w.factory)

    async def extract(_doc):
        raise TimeoutError("read timed out")
    monkeypatch.setattr(tasks.kb_ingest, "_extract_kb_text", extract)
    kb = await _kb(w, 2, name="Help")
    assert (await w.client.put(f"/api/v1/knowledge-bases/{kb}", json={"name": "Help center"})).status_code == 200
    doc = await _doc(w, kb, 2, status="pending", name="broken.pdf")
    await tasks.kb_ingest._process_kb_document(doc)
    got = await _lines(w, actor_id=w.users[2].id)
    assert [a.event_type for a in got] == ["kb.created", "kb.updated", "kb.document_failed"]
    assert got[1].metadata_ == {"changed": ["name"], "from": "Help"}
    assert got[2].target_name == "Help center" and got[2].metadata_["filename"] == "broken.pdf"
    assert got[2].metadata_["reason"]


async def test_a_schedule_added_paused_and_deleted_names_its_agent(w):
    aid = await w.agent(2)
    w.as_user(2)
    r = await w.client.post(f"/api/v1/agents/{aid}/schedules",
                            json={"cron_expression": "0 9 * * *", "task_description": "t", "name": "Morning"})
    assert r.status_code == 201, r.text
    sid = r.json()["data"]["id"]
    assert (await w.client.patch(f"/api/v1/agents/{aid}/schedules/{sid}/toggle", json={"is_active": False})).status_code == 200
    assert (await w.client.delete(f"/api/v1/agents/{aid}/schedules/{sid}")).status_code == 204
    got = await _lines(w, target_type="schedule", actor_id=w.users[2].id)
    assert [a.event_type for a in got] == ["schedule.created", "schedule.paused", "schedule.deleted"]
    assert {(a.agent_id, a.target_name, a.org_id) for a in got} == {(aid, "Morning", None)}


async def test_a_webhook_turned_on_and_its_url_replaced_never_shows_the_url(w):
    aid = await w.agent(0)
    w.as_user(0)
    made = await w.enable(aid)
    assert (await w.client.post(f"/api/v1/agents/{aid}/webhooks/regenerate")).status_code == 200
    got = await _lines(w, target_type="webhook", actor_id=w.users[0].id)
    assert [a.event_type for a in got] == ["webhook.enabled", "webhook.rotated"]
    token = made["trigger_url"].rsplit("/", 2)[-2]
    assert not any(token in repr((a.summary, a.metadata_)) for a in got)


async def test_a_year_of_lines_is_kept(w, monkeypatch):
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import update

    from app.models.activity import Activity
    from app.workers import tasks
    await _record(w, 0, None, summary="old")
    await _record(w, 0, None, summary="recent")
    async with w.factory() as db:
        await db.execute(update(Activity).where(Activity.summary == "old")
                         .values(created_at=datetime.now(timezone.utc) - timedelta(days=366)))
        await db.commit()

    class Redis:
        async def set(self, *_a, **_kw):
            return True
    monkeypatch.setattr(tasks.infra, "_get_session_factory", lambda: w.factory)

    async def redis():
        return Redis()
    monkeypatch.setattr(tasks.infra, "_get_redis", redis)
    assert await tasks.retention._prune_activities() >= 1
    assert [a.summary for a in await _lines(w, actor_id=w.users[0].id)] == ["recent"]


def _migrate(*args: str) -> None:
    import os
    import subprocess
    import sys
    from pathlib import Path
    subprocess.run([sys.executable, "-m", "alembic", *args], cwd=Path(__file__).resolve().parents[1],
                   env={**os.environ, "DATABASE_URL": PG_URL}, check=True, capture_output=True, timeout=120)


async def test_the_last_90_days_come_from_the_records_once_and_only_with_who_did_them(w):
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import update

    from app.models.agent import Agent
    from app.models.agent_version import AgentVersion
    from tests.test_kb_ui_pg import _doc, _kb
    ago = datetime.now(timezone.utc) - timedelta(days=10)
    mine, old = await w.agent(2), await w.agent(2)
    org = await w.org(0, [])
    theirs = await w.agent(0, org_id=org)
    kb = await _kb(w, 2, name="Docs")
    await _doc(w, kb, 2, status="error", name="broken.pdf")
    async with w.factory() as db:
        await db.execute(update(Agent).where(Agent.id == mine).values(created_at=ago))
        await db.execute(update(Agent).where(Agent.id == old).values(created_at=ago - timedelta(days=100)))
        for aid in (mine, theirs):
            db.add(AgentVersion(agent_id=aid, version=1, name="v", system_prompt="s", model_preference="auto",
                                tools=[], max_steps=5, max_budget=1, is_public=False, created_at=ago))
        await db.commit()
    w.as_user(2)                  # recorded as it happened: not again from the records
    r = await w.client.post("/api/v1/agents", json={"name": "Live", "system_prompt": "s"})
    live = r.json()["data"]["id"]
    for _ in range(2):            # done again (a downgrade and upgrade): nothing twice
        _migrate("downgrade", "ac0a1c2t3v4y")
        _migrate("upgrade", "head")
    assert [a.event_type for a in await _lines(w, agent_id=live)] == ["agent.created"]
    got = [a for a in await _lines(w, actor_id=w.users[2].id) if (a.metadata_ or {}).get("from_records")]
    kinds = sorted((a.event_type, a.target_name if a.target_type != "agent" else a.agent_id) for a in got)
    assert ("agent.created", mine) in kinds and ("agent.created", old) not in kinds
    assert kinds.count(("agent.created", mine)) == 1
    assert ("agent.updated", mine) in kinds
    assert ("kb.document_failed", "Docs") in kinds
    theirs_lines = [a for a in await _lines(w, actor_id=w.users[0].id) if a.agent_id == theirs]
    assert [a.event_type for a in theirs_lines] == ["agent.created"]   # nobody recorded who saved its version


# ── GET /activity (AC2) ─────────────────────────────────────


async def _page(w: World, **params) -> dict:
    r = await w.client.get("/api/v1/activity", params=params)
    assert r.status_code == 200, r.text
    return r.json()["data"]


async def _at(w: World, summary: str, when) -> None:
    from sqlalchemy import update

    from app.models.activity import Activity
    async with w.factory() as db:
        await db.execute(update(Activity).where(Activity.summary == summary).values(created_at=when))
        await db.commit()


async def test_a_day_is_the_viewers_day_and_its_runs_are_counted_as_the_dashboard_does(w):
    from datetime import datetime, timedelta, timezone

    from app.models.run import Run
    aid = await w.agent(2)
    now = datetime.now(timezone.utc)
    # 23:30 yesterday in UTC is 06:30 today at +07: today's for a viewer there.
    late = (now - timedelta(days=1)).replace(hour=23, minute=30, second=0, microsecond=0)
    async with w.factory() as db:
        for status, origin in (("success", None), ("error", None), ("timeout", None), ("success", "eval")):
            db.add(Run(agent_id=aid, user_id=w.users[2].id, task="t", status=status, origin=origin, created_at=late))
        await db.commit()
    await _record(w, 2, None, summary="late change")
    await _at(w, "late change", late)
    w.as_user(2)
    utc = await _page(w, period=7, tz="UTC")
    hcm = await _page(w, period=7, tz="Asia/Ho_Chi_Minh")
    utc_day, hcm_day = late.date().isoformat(), (late + timedelta(hours=7)).date().isoformat()
    assert {"date": utc_day, "runs": 3, "failed": 2, "succeeded": 1} in utc["days"]
    assert {"date": hcm_day, "runs": 3, "failed": 2, "succeeded": 1} in hcm["days"]
    assert hcm["window"]["tz"] == "Asia/Ho_Chi_Minh" and [i["summary"] for i in hcm["items"]] == ["late change"]


async def test_members_see_the_teams_changes_but_keys_and_access_only_managers(w):
    org = await w.org(0, [1])
    await _record(w, 0, org, "secret.created", target_type="secret", summary="added a secret")
    await _record(w, 0, org, "mcp.tool_unattended", target_type="mcp_server", summary="let it run")
    await _record(w, 0, org, "mcp.tool_approved", target_type="mcp_server", summary="approved")
    await _record(w, 1, org, "agent.created", summary="made a bot")
    await _record(w, 0, org, "run.completed", target_type="run", summary="an old run line")
    w.as_user(0)
    owner = await _page(w, period=7)
    assert {i["summary"] for i in owner["items"]} == {"added a secret", "let it run", "approved", "made a bot"}
    assert {i["kind"] for i in owner["items"]} == {"access", "tools", "agents"}
    w.as_user(1)
    member = await _page(w, period=7)
    assert {i["summary"] for i in member["items"]} == {"approved", "made a bot"}
    assert member["space"]["sees_access"] is False
    assert (await w.client.get("/api/v1/activity", params={"kind": "access"})).status_code == 403
    assert [i["summary"] for i in (await _page(w, actor_id=w.users[1].id))["items"]] == ["made a bot"]
    assert [i["summary"] for i in (await _page(w, kind="tools"))["items"]] == ["approved"]


async def test_one_agents_changes_pages_and_bad_filters(w):
    aid, other = await w.agent(2), await w.agent(2)
    for i in range(5):
        await _record(w, 2, None, target_id=aid, summary=f"change {i}")
    await _record(w, 2, None, target_id=other, summary="other agent")
    w.as_user(2)
    first = await _page(w, agent_id=aid, limit=3)
    assert [i["summary"] for i in first["items"]] == ["change 4", "change 3", "change 2"] and "days" in first
    rest = await _page(w, agent_id=aid, limit=3, cursor=first["next_cursor"])
    assert [i["summary"] for i in rest["items"]] == ["change 1", "change 0"] and rest["next_cursor"] is None
    assert "days" not in rest
    for bad in ({"period": 5}, {"tz": "Mars/Base"}, {"kind": "runs"}, {"start": "2026-10-10"},
                {"start": "2026-10-10", "end": "2026-10-01"}, {"start": "2024-01-01", "end": "2026-01-01"}):
        r = await w.client.get("/api/v1/activity", params=bad)
        assert r.status_code == 422, (bad, r.text)


async def test_a_range_of_days_and_someone_elses_own_changes_never(w):
    from datetime import datetime, timedelta, timezone
    await _record(w, 2, None, summary="in range")
    await _record(w, 2, None, summary="before")
    await _record(w, 1, None, summary="someone else's")
    day = datetime.now(timezone.utc) - timedelta(days=20)
    await _at(w, "in range", day)
    await _at(w, "before", day - timedelta(days=5))
    w.as_user(2)
    d = day.date()
    got = await _page(w, start=(d - timedelta(days=1)).isoformat(), end=d.isoformat())
    assert [i["summary"] for i in got["items"]] == ["in range"]
    assert [i["summary"] for i in (await _page(w, period=30, actor_id=w.users[1].id))["items"]] == ["in range", "before"]


# ── The period at a glance (§10, direction B) ───────────────


async def test_the_summary_counts_by_kind_thing_and_person(w):
    org = await w.org(0, [1])
    aid = await w.agent(0, org_id=org)
    await _record(w, 0, org, target_id=aid, summary="made")
    await _record(w, 0, org, "agent.updated", target_id=aid, summary="saved")
    await _record(w, 1, org, "kb.created", target_type="knowledge_base", target_id="kb1", summary="kb")
    await _record(w, 0, org, "secret.created", target_type="secret", target_id="s1", summary="secret")
    w.as_user(0)
    s = (await _page(w, period=7))["summary"]
    assert (s["changes"], s["things"]) == (4, 3)
    assert s["by_kind"] == {"agents": 2, "knowledge": 1, "tools": 0, "automations": 0, "access": 1, "team": 0}
    assert [(p["name"], p["changes"]) for p in s["people"]] == [("u0", 3), ("u1", 1)]
    w.as_user(1)
    s = (await _page(w, period=7))["summary"]
    assert "access" not in s["by_kind"] and s["changes"] == 3
    w.as_user(2)
    assert (await _page(w, period=7))["summary"]["people"] is None    # your own space


async def test_needs_a_look_says_what_is_wrong_now(w):
    from datetime import datetime, timedelta, timezone

    from app.models.agent_schedule import AgentSchedule
    from app.models.run import Run
    from tests.test_kb_ui_pg import _doc, _kb
    failing, flaky, fine = await w.agent(2), await w.agent(2), await w.agent(2)
    now = datetime.now(timezone.utc)

    def run(aid, status, mins, msg=None):
        return Run(agent_id=aid, user_id=w.users[2].id, task="t", status=status, error_message=msg,
                   created_at=now - timedelta(minutes=mins))
    async with w.factory() as db:
        db.add_all([run(failing, "success", 50), *[run(failing, "error", m, "AI provider quota is used up") for m in (40, 30, 20)],
                    run(flaky, "error", 30), run(flaky, "error", 20),                 # 2 in a row: not yet
                    run(fine, "error", 30), run(fine, "error", 25), run(fine, "error", 22), run(fine, "success", 10)])
        db.add(AgentSchedule(agent_id=fine, user_id=w.users[2].id, cron_expression="0 9 * * *", task_description="t",
                             is_active=False, paused_reason="failures", name="Morning"))
        await db.commit()
    kb = await _kb(w, 2, name="Docs")
    await _doc(w, kb, 2, status="error", name="broken.pdf")
    w.as_user(2)
    got = (await _page(w, period=7))["summary"]["attention"]
    kinds = {a["kind"]: a for a in got}
    assert kinds["failing_agent"]["agent_id"] == failing and kinds["failing_agent"]["runs"] == 3
    assert kinds["failing_agent"]["reason"] == "provider_quota"
    assert [a["agent_id"] for a in got if a["kind"] == "failing_agent"] == [failing]
    assert kinds["documents_failed"]["name"] == "Docs" and kinds["documents_failed"]["count"] == 1
    assert kinds["schedule_paused"]["name"] == "Morning" and kinds["schedule_paused"]["why"] == "failures"
    only = (await _page(w, period=7, agent_id=fine))["summary"]["attention"]
    assert [a["kind"] for a in only] == ["schedule_paused"]
    w.as_user(0)
    assert (await _page(w, period=7))["summary"]["attention"] == []   # not someone else's
