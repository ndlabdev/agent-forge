"""Insights › Analytics, in one call (docs/ANALYTICS_PLAN.md §6).

The same runs, space and days as the Dashboard (core/dashboard): an agent's
own runs (not eval runs, not runs made by another run), the space selected in
the app (an organization's owner and admins see everyone's), whole UTC days.
Optionally one agent and one source.

- Credits come from the ledger (core/org_usage's rule), so they include
  evals, images and optimizations — unless runs are filtered by agent or
  source: then only the charges of those runs (`credits_scope: "runs"`).
- Time is the time a run worked: its duration less any wait for a person to
  approve a tool call (as the Runs page shows it), as a median and a 95th
  percentile.
- Why runs failed: core/run_reasons, in SQL.

Every query is bounded; no cache (each request is a handful of indexed
aggregates).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import Date as SADate, Float, cast, extract, func, literal, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dashboard import Space, _own_runs, _space_runs, window
from app.core.run_reasons import FAILED, reason_sql
from app.models.agent import Agent
from app.models.run import Run, RunStatus

PERIODS = (7, 30, 90)
MAX_DAYS = 366
TOP_AGENTS = 5
# The sources a run of an agent's own can have (the Runs page's, less eval and step).
SOURCES = ("manual", "chat", "schedule", "batch", "widget", "webhook", "api")


class BadRange(ValueError):
    """A period or date range the report can't use."""


@dataclass(frozen=True)
class Window:
    since: datetime
    until: datetime | None    # exclusive; None: now
    days: int
    # The period before, as long.
    before: datetime

    @property
    def dates(self) -> list[date]:
        return [self.since.date() + timedelta(days=i) for i in range(self.days)]


def window_of(period: int | None, start: str | None, end: str | None) -> Window:
    """7, 30 or 90 whole UTC days to today, or start..end (both included)."""
    if start or end:
        try:
            s = date.fromisoformat(start or "")
            e = date.fromisoformat(end or "")
        except ValueError as exc:
            raise BadRange("Dates are YYYY-MM-DD") from exc
        if e < s:
            raise BadRange("The end is before the start")
        days = (e - s).days + 1
        if days > MAX_DAYS:
            raise BadRange(f"At most {MAX_DAYS} days")
        since = datetime(s.year, s.month, s.day, tzinfo=timezone.utc)
        return Window(since, since + timedelta(days=days), days, since - timedelta(days=days))
    if period not in PERIODS:
        raise BadRange("The period is 7, 30 or 90 days")
    since, before = window(period)
    return Window(since, None, period, before)


def _source_sql():
    from app.api.v1.runs import _source_of_run
    return _source_of_run()


def _waited_ms():
    """SQL: how long the run waited for a person (approvals), in ms — as the
    Runs page counts it (a request not decided yet: until now, at most its
    timeout)."""
    from app.models.approval_request import ApprovalRequest as A
    end = func.coalesce(A.decided_at, func.least(func.now(), A.created_at + func.make_interval(0, 0, 0, 0, 0, 0, A.timeout_seconds)))
    return (select(func.coalesce(func.sum(func.greatest(extract("epoch", end - A.created_at), 0)) * 1000, 0))
            .where(A.run_id == Run.id).correlate(Run).scalar_subquery())


def _worked_ms():
    return func.greatest(cast(Run.duration_ms, Float) - _waited_ms(), 0)


def _runs_where(space: Space, since: datetime, until: datetime | None, agent_id: str | None, source: str | None) -> list:
    where = [*_space_runs(space), *_own_runs(), Run.created_at >= since]
    if until is not None:
        where.append(Run.created_at < until)
    if agent_id:
        where.append(Run.agent_id == agent_id)
    if source:
        where.append(_source_sql() == source)
    return where


async def _credits(db: AsyncSession, user_id: str, space: Space, win: Window, agent_id: str | None,
                   source: str | None) -> tuple[int, int, dict[str, int]]:
    """Spent in the period, in the one before, and by day — by the ledger."""
    from app.core.org_usage import counts, spent
    from app.models.credit_transaction import CreditTransaction as T
    where = [counts, T.created_at >= win.before]
    if win.until is not None:
        where.append(T.created_at < win.until)
    if space.org_id is None:
        where += [T.user_id == user_id, T.org_id.is_(None)]
    else:
        where.append(T.org_id == space.org_id)
        if not space.everyone:
            where.append(T.user_id == user_id)
    q = select(cast(func.date_trunc("day", T.created_at), SADate).label("day"), func.sum(spent).label("n")).where(*where)
    if agent_id or source:
        # Only the charges of the runs shown.
        q = q.join(Run, Run.id == T.run_id).join(Agent, Agent.id == Run.agent_id).where(
            *_runs_where(space, win.before, win.until, agent_id, source))
    rows = (await db.execute(q.group_by(text("1")))).all()
    by_day = {str(r.day): int(r.n or 0) for r in rows}
    now_total = sum(n for d, n in by_day.items() if d >= str(win.since.date()))
    before_total = sum(n for d, n in by_day.items() if d < str(win.since.date()))
    return now_total, before_total, by_day


async def report(db: AsyncSession, user_id: str, space: Space, win: Window,
                 agent_id: str | None = None, source: str | None = None) -> dict:
    ok = Run.status == RunStatus.SUCCESS
    bad = Run.status.in_(FAILED)
    finished = Run.status.in_((RunStatus.SUCCESS, *FAILED))
    worked = _worked_ms()
    where = _runs_where(space, win.since, win.until, agent_id, source)
    base = select().select_from(Run).join(Agent, Agent.id == Run.agent_id)

    k = (await db.execute(base.add_columns(
        func.count().label("runs"), func.count().filter(ok).label("ok"), func.count().filter(bad).label("bad"),
        func.percentile_cont(0.5).within_group(worked).filter(finished).label("p50"),
        func.percentile_cont(0.95).within_group(worked).filter(finished).label("p95"),
        func.coalesce(func.sum(Run.total_cost), 0).label("cost"),
        func.coalesce(func.sum(Run.total_tokens), 0).label("tokens"),
    ).where(*where))).one()
    prev = (await db.execute(base.add_columns(func.count().label("runs"), func.count().filter(bad).label("bad"))
                             .where(*_runs_where(space, win.before, win.since, agent_id, source)))).one()
    # Eval runs, counted apart (Q1).
    evals = (await db.execute(select(func.count()).select_from(Run).join(Agent, Agent.id == Run.agent_id).where(
        *_space_runs(space), Run.origin == "eval", Run.created_at >= win.since,
        *([Run.created_at < win.until] if win.until is not None else []),
        *([Run.agent_id == agent_id] if agent_id else [])))).scalar_one()

    day = cast(func.date_trunc("day", Run.created_at), SADate)
    daily_rows = {str(r.day): r for r in (await db.execute(base.add_columns(
        day.label("day"), func.count().label("n"), func.count().filter(ok).label("ok"),
        func.count().filter(bad).label("bad"),
        func.percentile_cont(0.5).within_group(worked).filter(finished).label("p50"),
    ).where(*where).group_by(text("1")))).all()}

    credits, credits_before, credits_by_day = await _credits(db, user_id, space, win, agent_id, source)

    daily = []
    for d in win.dates:
        r = daily_rows.get(str(d))
        n, good, failed = (r.n, r.ok, r.bad) if r else (0, 0, 0)
        daily.append({
            "date": str(d), "succeeded": good, "failed": failed, "other": n - good - failed,
            "credits": credits_by_day.get(str(d), 0),
            # None on a day with no finished run — not 0%.
            "failure_rate": round(failed / (good + failed), 4) if good + failed else None,
            "median_ms": round(r.p50) if r and r.p50 is not None else None,
        })

    agents_total = (await db.execute(base.add_columns(func.count(func.distinct(Run.agent_id))).where(*where))).scalar_one()
    by_agent = (await db.execute(base.add_columns(
        Agent.id, Agent.name, func.count().label("runs"), func.count().filter(bad).label("bad"),
        func.percentile_cont(0.5).within_group(worked).filter(finished).label("p50"),
    ).where(*where).group_by(Agent.id, Agent.name).order_by(func.count().desc(), Agent.name).limit(TOP_AGENTS))).all()
    src = _source_sql().label("source")
    by_source = (await db.execute(base.add_columns(src, func.count().label("runs"), func.count().filter(bad).label("bad"))
                                  .where(*where).group_by(text("1")).order_by(func.count().desc()))).all()
    model = func.coalesce(Run.model_used, literal("none")).label("model")
    by_model = (await db.execute(base.add_columns(
        model, func.count().label("runs"), func.count().filter(bad).label("bad"),
        func.coalesce(func.sum(Run.total_cost), 0).label("cost"),
    ).where(*where).group_by(text("1")).order_by(func.count().desc()).limit(20))).all()
    reason = reason_sql().label("reason")
    by_reason = (await db.execute(base.add_columns(reason, func.count().label("runs"))
                                  .where(*where, bad).group_by(text("1")).order_by(func.count().desc()))).all()

    def ms(v) -> int | None:
        return round(v) if v is not None else None

    done = k.ok + k.bad
    return {
        "space": {"org_id": space.org_id, "name": space.org_name, "everyone": space.everyone},
        "range": {"start": str(win.since.date()), "end": str(win.dates[-1]), "days": win.days},
        "filters": {"agent_id": agent_id, "source": source},
        "kpis": {
            "runs": k.runs, "succeeded": k.ok, "failed": k.bad, "other": k.runs - done,
            "failure_rate": round(k.bad / done, 4) if done else None,
            "credits": credits,
            "credits_scope": "runs" if (agent_id or source) else "all",
            "provider_cost": round(float(k.cost), 6), "tokens": int(k.tokens),
            "median_ms": ms(k.p50), "p95_ms": ms(k.p95),
            "eval_runs": evals,
            "previous": {"runs": prev.runs, "failed": prev.bad, "credits": credits_before},
        },
        "daily": daily,
        "by_agent": {"total": agents_total, "top": [
            {"id": r.id, "name": r.name, "runs": r.runs, "failed": r.bad, "median_ms": ms(r.p50)} for r in by_agent]},
        "by_source": [{"source": r.source, "runs": r.runs, "failed": r.bad} for r in by_source],
        "by_model": [{"model": r.model, "runs": r.runs, "failed": r.bad, "provider_cost": round(float(r.cost), 6)}
                     for r in by_model],
        "by_reason": [{"reason": r.reason, "runs": r.runs} for r in by_reason],
    }


# ── CSV (the page's numbers, as tables) ──────────────────────

EXPORT_RUNS_MAX = 10_000


async def export_table(db: AsyncSession, user_id: str, space: Space, win: Window, kind: str,
                       agent_id: str | None = None, source: str | None = None
                       ) -> tuple[list[str], list[list], bool]:
    """(header, rows, truncated) for "summary", "cost_by_agent" (by agent) or
    "runs" — the same runs, credits and time as the report."""
    from app.core.org_usage import counts, spent
    from app.core.run_reasons import reason_sql
    from app.models.credit_transaction import CreditTransaction as T
    where = _runs_where(space, win.since, win.until, agent_id, source)
    rng = f"{win.since.date()} to {win.dates[-1]}"

    if kind == "summary":
        r = await report(db, user_id, space, win, agent_id, source)
        k = r["kpis"]
        rows = [
            ["Range (UTC days)", rng],
            ["Runs", k["runs"]],
            ["Succeeded", k["succeeded"]],
            ["Failed (errors and time-outs)", k["failed"]],
            ["Cancelled or not finished", k["other"]],
            ["Failure rate (% of finished)", round(100 * k["failure_rate"], 1) if k["failure_rate"] is not None else ""],
            ["Credits spent" + (" (these runs)" if k["credits_scope"] == "runs" else " (all charges)"), k["credits"]],
            ["AI provider cost (USD)", k["provider_cost"]],
            ["Tokens", k["tokens"]],
            ["Typical time worked (ms)", k["median_ms"] or ""],
            ["95% within (ms)", k["p95_ms"] or ""],
            ["Eval runs (not counted above)", k["eval_runs"]],
        ] + [[f"Failed: {x['reason']}", x["runs"]] for x in r["by_reason"]]
        return ["Metric", "Value"], rows, False

    # A run's charges, by the ledger.
    charges = (select(func.coalesce(func.sum(spent), 0)).where(T.run_id == Run.id, counts)
               .correlate(Run).scalar_subquery())
    base = select().select_from(Run).join(Agent, Agent.id == Run.agent_id).where(*where)
    if kind == "cost_by_agent":
        finished = Run.status.in_((RunStatus.SUCCESS, *FAILED))
        rows = (await db.execute(base.add_columns(
            Agent.name, func.count().label("runs"), func.count().filter(Run.status == RunStatus.SUCCESS).label("ok"),
            func.count().filter(Run.status.in_(FAILED)).label("bad"), func.sum(charges).label("credits"),
            func.coalesce(func.sum(Run.total_cost), 0).label("cost"), func.coalesce(func.sum(Run.total_tokens), 0).label("tokens"),
            func.percentile_cont(0.5).within_group(_worked_ms()).filter(finished).label("p50"),
        ).group_by(Agent.id, Agent.name).order_by(func.count().desc(), Agent.name))).all()
        return (["Agent", "Runs", "Succeeded", "Failed", "Credits", "AI provider cost (USD)", "Tokens", "Typical time worked (ms)"],
                [[x.name, x.runs, x.ok, x.bad, int(x.credits or 0), round(float(x.cost), 6), int(x.tokens),
                  round(x.p50) if x.p50 is not None else ""] for x in rows], False)

    rows = (await db.execute(base.add_columns(
        Run.id, Run.created_at, Agent.name, _source_sql().label("source"), Run.status, reason_sql().label("reason"),
        Run.model_used, Run.total_tokens, Run.total_cost, charges.label("credits"), Run.duration_ms,
        _waited_ms().label("waited"),
    ).order_by(Run.created_at.desc()).limit(EXPORT_RUNS_MAX))).all()
    out = [[x.id, x.created_at.isoformat(), x.name, x.source, x.status, x.reason or "", x.model_used or "",
            x.total_tokens, round(float(x.total_cost or 0), 6), int(x.credits or 0),
            max((x.duration_ms or 0) - int(x.waited or 0), 0) if x.duration_ms is not None else "", int(x.waited or 0)]
           for x in rows]
    return (["Run ID", "Created (UTC)", "Agent", "Source", "Status", "Why it failed", "Model", "Tokens",
             "AI provider cost (USD)", "Credits", "Time worked (ms)", "Waited for approval (ms)"],
            out, len(out) >= EXPORT_RUNS_MAX)
