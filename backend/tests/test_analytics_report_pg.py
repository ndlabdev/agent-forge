"""GET /analytics/report (docs/ANALYTICS_PLAN.md §6), on real Postgres: the
runs the Dashboard counts, credits by the ledger, time worked (less a wait
for a person), where runs came from, which model, why they failed (one rule
in SQL and Python), the range, the space, and the filters. Skipped unless
TEST_PG_URL."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]

NOW = lambda: datetime.now(timezone.utc)  # noqa: E731


async def _add(w: World, *rows) -> list:
    async with w.factory() as db:
        db.add_all(rows)
        await db.flush()
        ids = [r.id for r in rows]
        await db.commit()
    return ids


def _run(w: World, aid: str, who: int = 0, **kw):
    from app.models.run import Run
    return Run(agent_id=aid, user_id=w.users[who].id, task="t", status=kw.pop("status", "success"), **kw)


async def _report(w: World, **params) -> dict:
    r = await w.client.get("/api/v1/analytics/report", params=params or {"period": 30})
    assert r.status_code == 200, r.text
    return r.json()["data"]


async def test_counts_runs_as_the_dashboard_and_evals_apart(w):
    aid = await w.agent(0)
    (parent,) = await _add(w, _run(w, aid))
    await _add(w, _run(w, aid, status="error"), _run(w, aid, status="timeout"), _run(w, aid, status="running"),
               _run(w, aid, status="cancelled"), _run(w, aid, origin="eval"), _run(w, aid, origin="eval", status="error"),
               _run(w, aid, parent_run_id=parent), _run(w, aid, created_at=NOW() - timedelta(days=40)))
    w.as_user(0)
    k = (await _report(w))["kpis"]
    assert (k["runs"], k["succeeded"], k["failed"], k["other"]) == (5, 1, 2, 2)
    assert k["failure_rate"] == round(2 / 3, 4)      # of finished runs
    assert k["eval_runs"] == 2
    assert k["previous"]["runs"] == 1                 # 40 days ago: the 30 before
    dash = (await w.client.get("/api/v1/dashboard/summary", params={"period": 30})).json()["data"]["numbers"]
    assert (dash["runs"], dash["failed"]) == (k["runs"], k["failed"])


async def test_credits_by_the_ledger_and_by_the_runs_shown_when_filtered(w):
    from app.models.credit_transaction import CreditTransaction as T
    a, b = await w.agent(0), await w.agent(0)
    ra, rb = await _add(w, _run(w, a), _run(w, b))
    u0 = w.users[0].id

    def tx(type_, amount, run_id=None, days=0):
        return T(user_id=u0, type=type_, amount=amount, balance_after=0, run_id=run_id,
                 created_at=NOW() - timedelta(days=days))
    await _add(w, tx("deduction", -3, ra), tx("deduction", -5, rb), tx("deduction", -7),       # an eval suite, no run
               tx("refund", -2, ra),                                                     # a failed run's hold: nothing
               tx("deduction", -11, days=35))                                            # the period before
    w.as_user(0)
    k = (await _report(w))["kpis"]
    assert (k["credits"], k["credits_scope"], k["previous"]["credits"]) == (15, "all", 11)
    k = (await _report(w, period=30, agent_id=a))["kpis"]
    assert (k["credits"], k["credits_scope"], k["runs"]) == (3, "runs", 1)


async def test_time_is_time_worked_less_a_wait_for_approval(w):
    from app.models.approval_request import ApprovalRequest
    aid = await w.agent(0)
    waited, quick1, quick2 = await _add(w, _run(w, aid, duration_ms=3 * 3600_000 + 10_000),
                                        _run(w, aid, duration_ms=8_000), _run(w, aid, duration_ms=12_000))
    t0 = NOW() - timedelta(hours=4)
    await _add(w, ApprovalRequest(run_id=waited, user_id=w.users[0].id, agent_id=aid, step=1, tool_name="t",
                                  tool_input={}, status="approved", created_at=t0, decided_at=t0 + timedelta(hours=3)))
    w.as_user(0)
    k = (await _report(w))["kpis"]
    # 10s worked (3h waited), 8s, 12s → the middle is 10s, not 12s
    assert k["median_ms"] == 10_000
    assert k["p95_ms"] < 13_000


async def test_where_runs_came_from_which_model_and_the_source_filter(w):
    from app.models.agent_schedule import AgentSchedule
    from app.models.chat import ChatMessage, ChatSession
    aid = await w.agent(0)
    (sched,) = await _add(w, AgentSchedule(agent_id=aid, user_id=w.users[0].id, cron_expression="0 9 * * *",
                                           task_description="d", timezone="UTC"))
    (sess,) = await _add(w, ChatSession(agent_id=aid, user_id=w.users[0].id))
    chat_run, *_ = await _add(w, _run(w, aid, model_used="m1"), _run(w, aid, schedule_id=sched, model_used="m1"),
                              _run(w, aid, origin="webhook", status="error"), _run(w, aid, origin="widget"),
                              _run(w, aid, model_used="m2"))
    await _add(w, ChatMessage(session_id=sess, run_id=chat_run, sequence=1, role="assistant", content="hi"))
    w.as_user(0)
    d = await _report(w)
    assert {s["source"]: s["runs"] for s in d["by_source"]} == {"chat": 1, "schedule": 1, "webhook": 1, "widget": 1,
                                                                 "manual": 1}
    assert {m["model"]: (m["runs"], m["failed"]) for m in d["by_model"]} == {"m1": (2, 0), "m2": (1, 0), "none": (2, 1)}
    k = (await _report(w, period=30, source="webhook"))["kpis"]
    assert (k["runs"], k["failed"]) == (1, 1)
    r = await w.client.get("/api/v1/analytics/report", params={"period": 30, "source": "eval"})
    assert r.status_code == 422


REASON_CASES = [
    ("timeout", None, "time_limit"),
    ("error", "Task exceeded time limit", "time_limit"),
    ("error", "Step 1 failed: Task exceeded time limit", "time_limit"),
    ("error", "AI provider quota is used up: the Anthropic account has no credits left.", "provider_quota"),
    ("error", "AI provider is overloaded. Please try again later.", "provider_busy"),
    ("error", "429 Too Many Requests", "provider_busy"),
    ("error", "The AI provider rejected the request. This may be due to invalid input", "model_rejected"),
    ("error", "Insufficient credits to start this run", "out_of_credits"),
    ("error", "Max steps (15) reached without completing task", "step_limit"),
    ("error", "Unknown tool: web_fetch", "tools_unavailable"),
    ("error", "Something odd 100% _went_ wrong", "other"),
    ("error", "Invalid request id 42", "other"),      # "invalid_request" — "_" is a letter here, not LIKE's any-character
    ("error", None, "other"),
]


async def test_why_runs_failed_one_rule_in_sql_and_python(w):
    from sqlalchemy import select

    from app.core.run_reasons import reason_of, reason_sql
    from app.models.run import Run
    aid = await w.agent(0)
    ids = await _add(w, *[_run(w, aid, status=s, error_message=m) for s, m, _ in REASON_CASES],
                     _run(w, aid), _run(w, aid, status="cancelled", error_message="time limit"))
    async with w.factory() as db:
        got = dict((await db.execute(select(Run.id, reason_sql()).where(Run.id.in_(ids)))).all())
    for (status, msg, want), rid in zip(REASON_CASES, ids):
        assert got[rid] == want == reason_of(status, msg), (status, msg)
    assert got[ids[-2]] is None and got[ids[-1]] is None     # not failed: no reason
    w.as_user(0)
    reasons = {r["reason"]: r["runs"] for r in (await _report(w))["by_reason"]}
    assert reasons["time_limit"] == 3 and reasons["provider_busy"] == 2 and reasons["other"] == 3


async def test_the_range_whole_days_custom_and_refusals(w):
    aid = await w.agent(0)
    await _add(w, _run(w, aid, created_at=NOW() - timedelta(days=2)), _run(w, aid, status="running"))
    w.as_user(0)
    d = await _report(w, period=7)
    assert len(d["daily"]) == 7 and d["range"]["days"] == 7
    rates = [x["failure_rate"] for x in d["daily"]]
    assert rates[-3] == 0.0 and rates[-2] is None and rates[-1] is None    # no finished run: no rate
    today = NOW().date()
    d = await _report(w, start=str(today - timedelta(days=3)), end=str(today - timedelta(days=1)))
    assert (d["range"]["days"], d["kpis"]["runs"]) == (3, 1)
    for bad in ({"period": 14}, {"start": "2026-10-10", "end": "2026-10-01"}, {"start": "2024-01-01", "end": "2026-01-01"},
                {"start": "yesterday", "end": "today"}):
        r = await w.client.get("/api/v1/analytics/report", params=bad)
        assert r.status_code == 422, bad


async def test_the_space_and_the_top_agents(w):
    org = await w.org(0, [1])
    agents = [await w.agent(0, org_id=org) for _ in range(7)]
    for i, aid in enumerate(agents):
        await _add(w, *[_run(w, aid, who=i % 2) for _ in range(i + 1)])
    mine = await w.agent(0)
    await _add(w, _run(w, mine))
    w.as_user(0)                          # the owner: everyone's runs in it
    d = await _report(w)
    assert d["space"]["org_id"] == org and d["kpis"]["runs"] == 28
    assert d["by_agent"]["total"] == 7 and [a["runs"] for a in d["by_agent"]["top"]] == [7, 6, 5, 4, 3]
    w.as_user(1)                          # a member: their own
    assert (await _report(w))["kpis"]["runs"] == 12


# ── CSV: the page's numbers as tables ────────────────────────


@pytest.fixture
def no_export_limit(w):
    from app.core import rate_limit
    app = w.client._transport.app
    for name in dir(rate_limit):
        if name.endswith("_rate_limit"):
            app.dependency_overrides[getattr(rate_limit, name)] = lambda: None


async def _csv(w: World, report: str, **params) -> list[list[str]]:
    import csv
    import io
    r = await w.client.get("/api/v1/analytics/export", params={"report": report, "format": "csv", "period": 30, **params})
    assert r.status_code == 200, r.text
    return list(csv.reader(io.StringIO(r.text)))


async def test_csv_has_the_pages_numbers(w, no_export_limit):
    from app.models.credit_transaction import CreditTransaction as T
    from app.models.agent import Agent
    from sqlalchemy import update
    aid = await w.agent(0)
    async with w.factory() as db:
        await db.execute(update(Agent).where(Agent.id == aid).values(name="=HYPERLINK(1)"))
        await db.commit()
    ok, bad = await _add(w, _run(w, aid, duration_ms=4000), _run(w, aid, status="error", error_message="AI provider is overloaded"))
    await _add(w, _run(w, aid, origin="eval"),
               T(user_id=w.users[0].id, type="deduction", amount=-4, balance_after=0, run_id=ok),
               T(user_id=w.users[0].id, type="deduction", amount=-6, balance_after=0))    # an eval suite
    w.as_user(0)
    k = (await _report(w))["kpis"]
    summary = {row[0]: row[1] for row in (await _csv(w, "summary"))[1:]}
    assert summary["Runs"] == str(k["runs"]) == "2"
    assert summary["Failed (errors and time-outs)"] == "1" and summary["Eval runs (not counted above)"] == "1"
    assert summary["Credits spent (all charges)"] == "10" and summary["Failed: provider_busy"] == "1"
    by_agent = await _csv(w, "cost_by_agent")
    assert by_agent[1][0].startswith("'") and by_agent[1][1:5] == ["2", "1", "1", "4"]   # a formula is defused
    runs = await _csv(w, "runs")
    head, rows = runs[0], {r[0]: dict(zip(runs[0], r)) for r in runs[1:]}
    assert "Why it failed" in head and len(rows) == 2
    assert rows[bad]["Why it failed"] == "provider_busy" and rows[ok]["Credits"] == "4"
    assert rows[ok]["Source"] == "manual" and rows[ok]["Time worked (ms)"] == "4000"


# ── Down to the runs: the Runs page shows the very runs counted ──


async def test_each_number_opens_the_same_runs_on_the_runs_page(w):
    aid = await w.agent(0)
    yesterday = NOW() - timedelta(days=1)
    await _add(w, *[_run(w, aid, status=s, error_message=m) for s, m, _ in REASON_CASES],
               _run(w, aid), _run(w, aid, status="cancelled"),
               _run(w, aid, created_at=yesterday.replace(hour=23, minute=59)),
               _run(w, aid, status="timeout", created_at=yesterday.replace(hour=0, minute=1)))
    w.as_user(0)
    d = await _report(w)

    async def listed(**params) -> int:
        r = await w.client.get("/api/v1/runs", params={"limit": 100, **params})
        assert r.status_code == 200, r.text
        return len(r.json()["data"])

    rng = {"date_from": d["range"]["start"], "date_to": d["range"]["end"]}
    assert await listed(**rng) == d["kpis"]["runs"]
    assert await listed(status="failed", **rng) == d["kpis"]["failed"]
    for x in d["by_reason"]:
        assert await listed(status="failed", reason=x["reason"], **rng) == x["runs"], x
    day = str(yesterday.date())
    on_day = next(x for x in d["daily"] if x["date"] == day)
    # a whole day: 00:01 and 23:59 both in
    assert await listed(date_from=day, date_to=day) == on_day["succeeded"] + on_day["failed"] + on_day["other"] == 2
    r = await w.client.get("/api/v1/runs", params={"reason": "nonsense"})
    assert r.status_code == 422
