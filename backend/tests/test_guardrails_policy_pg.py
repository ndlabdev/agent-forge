"""Guardrails as policy, on real Postgres (docs/GUARDRAILS_PLAN.md G4): an
organization's minimum (who may set it, that its agents' runs keep it), the
guardrails kept in an agent's versions but never brought back by a restore, and
the alert on runs guardrails flagged. Skipped unless TEST_PG_URL."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


@pytest.fixture
def no_limits(monkeypatch):
    from app.api.v1 import agent_versions
    from app.api.v1 import agents as agents_api

    async def no_limit(*_a, **_kw):
        return None
    monkeypatch.setattr(agents_api, "check_rate_limit", no_limit)
    monkeypatch.setattr(agent_versions, "check_rate_limit", no_limit)


async def test_an_organizations_minimum_who_sets_it_and_its_agents_keep_it(w):  # noqa: F811
    from app.core.engine import core
    from app.models.agent import Agent
    from app.models.audit_log import AuditLog
    from sqlalchemy import select
    org = await w.org(0, [1])
    aid = await w.agent(0, org_id=org)
    personal = await w.agent(0)

    w.as_user(1)  # a member sees it, can't change it
    r = await w.client.get("/api/v1/orgs/guardrails")
    assert r.status_code == 200 and r.json()["data"] == {"floor": None, "can_edit": False}
    r = await w.client.put("/api/v1/orgs/guardrails", json={"floor": {"pii": {"input": "hide"}}})
    assert r.status_code == 403

    w.as_user(0)
    r = await w.client.put("/api/v1/orgs/guardrails", json={
        "floor": {"pii": {"input": "hide"}, "injection": {"mode": "warn"}, "actions": {"rule_of_two": True}}})
    assert r.status_code == 200, r.text
    assert r.json()["data"]["floor"]["pii"]["input"] == "hide"

    async with w.factory() as db:
        agent = await db.get(Agent, aid)
        floor = await core._org_floor(db, agent)
        assert floor["injection"]["mode"] == "warn" and floor["actions"]["rule_of_two"] is True
        assert await core._org_floor(db, await db.get(Agent, personal)) is None  # personal agents: untouched
        audit = (await db.execute(select(AuditLog.details).where(AuditLog.action == "org_guardrails_updated"))
                 ).scalars().all()
        assert any(f"org={org}" in d and "pii_in=hide" in d for d in audit)

    # The agent's settings say what the organization requires.
    p = (await w.client.get(f"/api/v1/agents/{aid}/risk-profile")).json()["data"]
    assert p["org_floor"]["pii"]["input"] == "hide"

    r = await w.client.put("/api/v1/orgs/guardrails", json={"floor": None})
    assert r.status_code == 200 and r.json()["data"]["floor"] is None


async def test_guardrails_are_kept_in_versions_but_a_restore_leaves_them(w, no_limits):  # noqa: F811
    w.as_user(0)
    aid = await w.agent(0)
    r = await w.client.put(f"/api/v1/agents/{aid}", json={"guardrails": {"injection": {"mode": "block"}}})
    assert r.status_code == 200, r.text
    versions = (await w.client.get(f"/api/v1/agents/{aid}/versions")).json()
    assert versions["meta"]["current_changed"] == ["guardrails"]  # the change made a version, and says so
    first = versions["data"][-1]["version"]
    diff = (await w.client.get(f"/api/v1/agents/{aid}/versions/{first}/diff")).json()["data"]
    assert [d["field"] for d in diff] == ["guardrails"]

    # Going back to the version before doesn't turn the protection off.
    r = await w.client.post(f"/api/v1/agents/{aid}/versions/{first}/restore")
    assert r.status_code == 200, r.text
    assert r.json()["data"]["guardrails"]["injection"]["mode"] == "block"


async def test_the_alert_on_runs_guardrails_flagged(w):  # noqa: F811
    from app.core import alerts
    from app.models.alert_rule import AlertRule
    from app.models.run import Run
    aid = await w.agent(0)
    now = datetime.now(timezone.utc)
    async with w.factory() as db:
        for events in ([{"check": "injection", "direction": "tool_result", "action": "warned"}],
                       [{"check": "pii", "direction": "input", "action": "hidden"}],      # routine: not counted
                       [{"check": "pii", "direction": "output", "action": "blocked"}],    # blocked: counted
                       [{"check": "prompt_leak", "direction": "output", "action": "logged"}],
                       None):
            db.add(Run(agent_id=aid, user_id=w.users[0].id, task="t", status="success", guardrail_events=events,
                       created_at=now - timedelta(minutes=5), completed_at=now - timedelta(minutes=4)))
        await db.commit()
        rule = AlertRule(user_id=w.users[0].id, agent_id=aid, name="flags", metric="guardrail_flags",
                         operator="gte", threshold=1, window_minutes=60)
        assert await alerts.measure(db, rule, now) == {aid: 3.0}
        preview = await alerts.preview(db, rule, now)
        assert preview["open_now"] == 1 and preview["runs"] == 5
        assert alerts.headline(rule, "Bot", 3.0) == "Bot: guardrails flagged 3 runs in the last hour"
