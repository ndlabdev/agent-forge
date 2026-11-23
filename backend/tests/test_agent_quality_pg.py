"""An agent's Overview › Quality and the guardrails it starts with, on real
Postgres (docs/features/evals.md §8, docs/GUARDRAILS_PLAN.md G2): its own
runs by month with ratings, when versions were saved, its tests by version;
a suite made from the answers rated up; the rule of two's profile; a new
agent starts with the rule of two on. Skipped unless TEST_PG_URL."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


async def _runs(w: World, aid: str, *specs: dict) -> list[str]:  # noqa: F811
    from app.models.run import Run
    ids = []
    async with w.factory() as db:
        for spec in specs:
            run = Run(agent_id=aid, user_id=w.users[spec.pop("user", 0)].id, task=spec.pop("task", "t"), **spec)
            db.add(run)
            await db.flush()
            ids.append(run.id)
        await db.commit()
    return ids


async def test_quality_counts_its_own_runs_by_month_with_ratings_and_versions(w):  # noqa: F811
    from app.models.agent_version import AgentVersion
    from app.models.eval import EvalRun, EvalSuite
    aid, other = await w.agent(0), await w.agent(0)
    (parent,) = await _runs(w, other, {"status": "success"})
    now = datetime.now(timezone.utc)
    last_month = (now.replace(day=1) - timedelta(days=2))
    await _runs(w, aid,
                {"status": "success", "rating": 1, "result": "good", "task": "Summarize A"},
                {"status": "success", "rating": -1, "result": "meh", "task": "Summarize B"},
                {"status": "timeout"},
                {"status": "success", "created_at": last_month, "rating": 1, "result": "ok", "task": "Old one"},
                {"status": "success", "origin": "eval"},                 # an eval's: not counted
                {"status": "success", "parent_run_id": parent})          # a step of another: not counted
    async with w.factory() as db:
        db.add(AgentVersion(agent_id=aid, version=1, name="a", system_prompt="s", model_preference="auto",
                            tools=[], max_steps=5, max_budget=1, is_public=False, created_at=now))
        suite = EvalSuite(agent_id=aid, user_id=w.users[0].id, name="Core", cases=[{"input": "x", "assertions": []}])
        db.add(suite)
        await db.flush()
        for i, (version, passed) in enumerate(((1, 3), (2, 2), (2, 1))):  # v2 twice: the latest counts
            db.add(EvalRun(suite_id=suite.id, agent_id=aid, user_id=w.users[0].id, agent_version=version,
                           status="completed", total_cases=3, passed=passed, failed=3 - passed,
                           created_at=now + timedelta(seconds=i)))
        db.add(EvalRun(suite_id=suite.id, agent_id=aid, user_id=w.users[0].id, agent_version=3,
                       status="completed", total_cases=3, passed=0, draft={"system_prompt": "x"}))  # a test of unsaved changes
        await db.commit()

    w.as_user(0)
    r = await w.client.get(f"/api/v1/agents/{aid}/quality")
    assert r.status_code == 200, r.text
    q = r.json()["data"]
    assert q["totals"] == {"runs": 4, "finished": 3, "failed": 1, "rated_up": 2, "rated_down": 1}
    assert [m["month"] for m in q["months"]] == [last_month.strftime("%Y-%m"), now.strftime("%Y-%m")]
    assert q["months"][-1] == {"month": now.strftime("%Y-%m"), "runs": 3, "finished": 2, "failed": 1,
                               "rated_up": 1, "rated_down": 1}
    assert [v["version"] for v in q["versions_saved"]] == [2]  # the row kept v1's settings: v2 began then
    assert [r["task"] for r in q["rated_down"]] == ["Summarize B"]
    assert q["good_answers"] == 2
    assert q["suites_not_run"] == []
    (tests,) = q["tests"]
    assert [(v["version"], v["passed"], v["total"]) for v in tests["versions"]] == [(1, 3, 3), (2, 1, 3)]

    # Someone it isn't shared with can't read it.
    w.as_user(1)
    assert (await w.client.get(f"/api/v1/agents/{aid}/quality")).status_code == 404


async def test_a_suite_from_the_answers_rated_up(w, monkeypatch):  # noqa: F811
    from app.api.v1 import eval_harness

    async def no_limit(*_a, **_kw):
        return None
    monkeypatch.setattr(eval_harness, "check_rate_limit", no_limit)
    aid = await w.agent(0)
    now = datetime.now(timezone.utc)
    await _runs(w, aid,
                {"status": "success", "rating": 1, "result": "Answer one", "task": "Question one",
                 "created_at": now - timedelta(minutes=5)},
                # the same task asked again later: the newest one is the case
                {"status": "success", "rating": 1, "result": "Again", "task": "question   ONE", "created_at": now},
                {"status": "success", "rating": 1, "result": "Answer two", "task": "Question two"},
                {"status": "success", "rating": -1, "result": "Bad", "task": "Question three"},
                {"status": "error", "rating": 1, "task": "Question four"},
                {"status": "success", "rating": 1, "result": "Theirs", "task": "Not mine", "user": 1})
    w.as_user(0)
    r = await w.client.post(f"/api/v1/agents/{aid}/eval-suites/from-rated")
    assert r.status_code == 201, r.text
    suite = r.json()["data"]
    assert suite["name"] == "Answers rated up"
    assert sorted(c["input"] for c in suite["cases"]) == ["Question two", "question   ONE"]
    assert all(c["assertions"][0]["type"] == "judge" and "Reference answer" in c["assertions"][0]["criteria"]
               for c in suite["cases"])
    # Made, not run yet: the Quality block says so instead of offering to make it again.
    q = (await w.client.get(f"/api/v1/agents/{aid}/quality")).json()["data"]
    assert q["tests"] == [] and q["suites_not_run"] == ["Answers rated up"]

    empty = await w.agent(0)
    r = await w.client.post(f"/api/v1/agents/{empty}/eval-suites/from-rated")
    assert r.status_code == 400 and r.json()["detail"]["code"] == "NO_RATED_ANSWERS"


async def test_risk_profile_and_a_new_agent_starts_with_the_rule_of_two(w, monkeypatch):  # noqa: F811
    from app.api.v1 import agents as agents_api

    async def no_limit(*_a, **_kw):
        return None
    monkeypatch.setattr(agents_api, "check_rate_limit", no_limit)
    w.as_user(0)
    r = await w.client.post("/api/v1/agents", json={
        "name": "Researcher", "system_prompt": "Research and email the summary.",
        "tools": ["web_search", "email_send"]})
    assert r.status_code in (200, 201), r.text
    agent = r.json()["data"]
    assert agent["guardrails"]["actions"]["rule_of_two"] is True

    p = (await w.client.get(f"/api/v1/agents/{agent['id']}/risk-profile")).json()["data"]
    assert p["reads_outside"] == ["web_search"] and p["acts"] == ["email_send"] and p["private_data"] == []
    assert p["all_three"] is False and p["rule_of_two"] is True

    r = await w.client.put(f"/api/v1/agents/{agent['id']}", json={
        "guardrails": {"actions": {"rule_of_two": False, "email_to": ["@Acme.com"], "web_hosts": ["*.acme.com"]}}})
    assert r.status_code == 200, r.text
    assert r.json()["data"]["guardrails"]["actions"] == {"rule_of_two": False, "email_to": ["@acme.com"],
                                                         "web_hosts": ["*.acme.com"]}
    r = await w.client.put(f"/api/v1/agents/{agent['id']}", json={
        "guardrails": {"actions": {"web_hosts": ["https://acme.com/path"]}}})
    assert r.status_code == 422
