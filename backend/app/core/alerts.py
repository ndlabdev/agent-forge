"""Alert rules: what they measure, the incidents they open, what they tell
(docs/ALERTS_PLAN.md A2–A10).

A rule watches one agent, or each agent of a space on its own. Every check
(the `evaluate_alert_rules` beat task) measures it per agent; where the
condition holds an incident opens — once — and is told; while it lasts the
rule may remind; when it no longer holds the incident ends and, if the rule
asks, that is told too. A snoozed rule keeps its incidents and tells nobody.

What a rule counts: the runs its owner sees (their own; everyone's on an
agent they manage), of the agents of its space — not an eval's runs, nor the
runs a run makes for its steps or delegations. Spending (credits, provider
cost) counts every run that spent, steps included: their parent spends nothing
itself.
"""

from __future__ import annotations

import bisect
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Iterable

from sqlalchemy import case, cast, func, literal, or_, select
from sqlalchemy.dialects.postgresql import JSONPATH
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent_access import Access, accessible_agents
from app.core.run_access import visible_runs
from app.core.run_reasons import reason_sql
from app.models.agent import Agent
from app.models.alert_rule import AlertEvent, AlertEventKind, AlertIncident, AlertMetric, AlertRule, AlertState
from app.models.run import Run, RunStatus

logger = logging.getLogger(__name__)

FAILED = (RunStatus.ERROR, RunStatus.TIMEOUT)
FINISHED = (RunStatus.SUCCESS, RunStatus.ERROR, RunStatus.TIMEOUT)  # a stopped run is neither
EVAL_ORIGIN = "eval"
# A streak looks this far back for the run that broke it; context looks back
# this far for reasons; a preview replays this many days.
LOOKBACK = timedelta(days=30)
DAY = timedelta(hours=24)
# Rules whose metric counts runs over a window: a check, or a preview, every
# so often within it.
SPENDING = (AlertMetric.CREDITS_PER_DAY, AlertMetric.COST_PER_DAY)
RECENT_FAILURES = 5
PREVIEW_MAX_RUNS = 50_000

REASON_LABELS = {
    "time_limit": "it ran out of time",
    "provider_quota": "AI provider quota is used up",
    "provider_busy": "the AI provider was busy or rate-limited",
    "model_rejected": "the AI provider rejected the request",
    "out_of_credits": "not enough credits",
    "step_limit": "it reached its step limit",
    "tools_unavailable": "a tool wasn't available",
    "other": "another error",
}


def compare(value: float, operator: str, threshold: float) -> bool:
    return {"gt": value > threshold, "gte": value >= threshold,
            "lt": value < threshold, "lte": value <= threshold}.get(operator, False)


def window_text(minutes: int) -> str:
    if minutes % 1440 == 0:
        days = minutes // 1440
        return "day" if days == 1 else f"{days} days"
    if minutes % 60 == 0:
        hours = minutes // 60
        return "hour" if hours == 1 else f"{hours} hours"
    return f"{minutes} min"


def value_text(metric: str, value: float) -> str:
    if metric == AlertMetric.ERROR_RATE:
        return f"{value:.0f}%"
    if metric == AlertMetric.AVG_DURATION:
        return f"{value / 1000:.1f} s" if value < 60_000 else f"{value / 60_000:.1f} min"
    if metric == AlertMetric.COST_PER_DAY:
        return f"${value:.2f}"
    return f"{value:,.0f}"


def headline(rule: AlertRule, agent: str, value: float) -> str:
    """What is wrong, in a line: "Price Checker: 22% of runs failed in the last 30 min"."""
    m, v, w = rule.metric, value_text(rule.metric, value), window_text(rule.window_minutes)
    if m == AlertMetric.CONSECUTIVE_FAILURES:
        return f"{agent}: {v} runs in a row failed"
    if m == AlertMetric.ERROR_RATE:
        return f"{agent}: {v} of runs failed in the last {w}"
    if m == AlertMetric.AVG_DURATION:
        return f"{agent}: runs took {v} on average over the last {w}"
    if m == AlertMetric.CREDITS_PER_DAY:
        return f"{agent}: {v} credits spent in the last 24 hours"
    if m == AlertMetric.COST_PER_DAY:
        return f"{agent}: {v} provider cost in the last 24 hours"
    if m == AlertMetric.GUARDRAIL_FLAGS:
        return f"{agent}: guardrails flagged {v} run{'' if value == 1 else 's'} in the last {w}"
    if rule.operator in ("lt", "lte"):
        return f"{agent}: {'no' if value == 0 else 'only ' + v} runs in the last {w}"
    return f"{agent}: {v} runs in the last {w}"


def detail(context: dict | None, metric: str | None = None) -> str:
    """Why, and since when — from an incident's context. Why runs failed only
    for a rule about failures (not, say, an agent that stopped running)."""
    if not context:
        return ""
    parts = []
    if context.get("failing_since") and context.get("in_a_row"):
        since = datetime.fromisoformat(context["failing_since"])
        since = f"{since:%b} {since.day}"
        parts.append(f"Every run has failed since {since}.")
    reasons = context.get("reasons") or []
    if reasons and metric in (None, AlertMetric.CONSECUTIVE_FAILURES, AlertMetric.ERROR_RATE):
        top = reasons[0]
        parts.append(f"Most often: {REASON_LABELS.get(top['code'], top['code'])} "
                     f"({top['count']:,} of {context.get('failed', 0):,} failures in 30 days).")
    if context.get("schedules_on"):
        n = context["schedules_on"]
        parts.append(f"{n} schedule{'s are' if n > 1 else ' is'} still on.")
    return " ".join(parts)


# ── What a rule counts ───────────────────────────────────────


def space_agents(rule: AlertRule) -> Any:
    """Ids of the agents of the rule's space its owner may use."""
    space = Agent.org_id.is_(None) if rule.org_id is None else Agent.org_id == rule.org_id
    return select(Agent.id).where(space, Agent.is_active.is_(True), accessible_agents(rule.user_id, Access.USE))


def counted(rule: AlertRule, *, spending: bool = False) -> list:
    where = [visible_runs(rule.user_id), Run.agent_id.in_(space_agents(rule))]
    if rule.agent_id:
        where.append(Run.agent_id == rule.agent_id)
    if not spending:
        where += [Run.parent_run_id.is_(None), or_(Run.origin.is_(None), Run.origin != EVAL_ORIGIN)]
    return where


# What guardrails "saw something" means for an alert: not routine hiding or
# masking of personal data, but a likely attack or anything blocked.
_FLAG_PATH = ('$[*] ? (@.check == "injection" || @.check == "prompt_leak" || @.check == "destination" '
              '|| @.check == "rule_of_two" || @.action == "blocked")')


def flagged_sql() -> Any:
    return func.coalesce(func.jsonb_path_exists(Run.guardrail_events, cast(_FLAG_PATH, JSONPATH)), False)


def flagged(events: list | None) -> bool:
    return any(e.get("check") in ("injection", "prompt_leak", "destination", "rule_of_two")
               or e.get("action") == "blocked" for e in events or [])


def _when():  # when a run ended — or began, for one with no end time
    return func.coalesce(Run.completed_at, Run.created_at)


async def measure(db: AsyncSession, rule: AlertRule, now: datetime) -> dict[str, float | None]:
    """The rule's metric now, per agent: {agent_id: value}; None where there
    is nothing to measure. A rule on one agent always has that agent."""
    since = now - timedelta(minutes=rule.window_minutes)
    m = rule.metric
    out: dict[str, float | None] = {}
    if m == AlertMetric.ERROR_RATE:
        rows = (await db.execute(
            select(Run.agent_id, func.count(), func.count(case((Run.status.in_(FAILED), 1))))
            .where(*counted(rule), Run.status.in_(FINISHED), Run.created_at >= since)
            .group_by(Run.agent_id))).all()
        out = {a: (100.0 * f / t if t >= max(rule.min_runs, 1) else None) for a, t, f in rows}
    elif m == AlertMetric.CONSECUTIVE_FAILURES:
        back = now - LOOKBACK
        last_ok = (select(Run.agent_id, func.max(_when()).label("t"))
                   .where(*counted(rule), Run.status == RunStatus.SUCCESS, Run.created_at >= back)
                   .group_by(Run.agent_id).subquery())
        rows = (await db.execute(
            select(Run.agent_id, func.count())
            .outerjoin(last_ok, last_ok.c.agent_id == Run.agent_id)
            .where(*counted(rule), Run.status.in_(FAILED), Run.created_at >= back,
                   or_(last_ok.c.t.is_(None), _when() > last_ok.c.t))
            .group_by(Run.agent_id))).all()
        out = {a: float(n) for a, n in rows}
        if rule.agent_id:
            out.setdefault(rule.agent_id, 0.0)
    elif m == AlertMetric.AVG_DURATION:
        rows = (await db.execute(
            select(Run.agent_id, func.avg(Run.duration_ms))
            .where(*counted(rule), Run.status.in_(FINISHED), Run.duration_ms.is_not(None), Run.created_at >= since)
            .group_by(Run.agent_id))).all()
        out = {a: float(v) for a, v in rows if v is not None}
    elif m == AlertMetric.RUN_COUNT:
        rows = (await db.execute(
            select(Run.agent_id, func.count()).where(*counted(rule), Run.created_at >= since)
            .group_by(Run.agent_id))).all()
        out = {a: float(n) for a, n in rows}
        if rule.agent_id:
            out.setdefault(rule.agent_id, 0.0)
    elif m == AlertMetric.GUARDRAIL_FLAGS:
        rows = (await db.execute(
            select(Run.agent_id, func.count()).where(*counted(rule), Run.created_at >= since, flagged_sql())
            .group_by(Run.agent_id))).all()
        out = {a: float(n) for a, n in rows}
        if rule.agent_id:
            out.setdefault(rule.agent_id, 0.0)
    elif m in SPENDING:
        col = Run.credits_used if m == AlertMetric.CREDITS_PER_DAY else Run.total_cost
        rows = (await db.execute(
            select(Run.agent_id, func.coalesce(func.sum(col), 0))
            .where(*counted(rule, spending=True), Run.created_at >= now - DAY)
            .group_by(Run.agent_id))).all()
        out = {a: float(v) for a, v in rows}
        if rule.agent_id:
            out.setdefault(rule.agent_id, 0.0)
    if rule.agent_id:
        out = {rule.agent_id: out.get(rule.agent_id)}
    return out


async def context_of(db: AsyncSession, rule: AlertRule, agent_id: str, now: datetime) -> dict:
    """Why and since when, about one agent: its failures of the last 30 days
    and their commonest reasons, its latest failed runs, a streak's start (no
    look-back limit — asked when an incident begins or reminds), its last run,
    the schedules still on."""
    from app.models.agent_schedule import AgentSchedule
    one = AlertRule(user_id=rule.user_id, org_id=rule.org_id, agent_id=agent_id, metric=rule.metric)
    where = counted(one)
    back = now - LOOKBACK
    total, failed, last_run = (await db.execute(
        select(func.count(), func.count(case((Run.status.in_(FAILED), 1))), func.max(Run.created_at))
        .where(*where, Run.created_at >= back))).one()
    reasons = (await db.execute(
        select(reason_sql().label("code"), func.count().label("n"))
        .where(*where, Run.status.in_(FAILED), Run.created_at >= back)
        .group_by("code").order_by(func.count().desc()).limit(3))).all()
    recent = (await db.execute(
        select(Run.id, _when()).where(*where, Run.status.in_(FAILED))
        .order_by(_when().desc()).limit(RECENT_FAILURES))).all()
    schedules_on = (await db.execute(
        select(func.count()).select_from(AgentSchedule)
        .where(AgentSchedule.agent_id == agent_id, AgentSchedule.is_active.is_(True)))).scalar_one()
    ctx: dict[str, Any] = {
        "runs": total, "failed": failed,
        "reasons": [{"code": c, "count": n} for c, n in reasons],
        "recent_failures": [{"id": i, "at": t.isoformat()} for i, t in recent],
        "last_run_at": last_run.isoformat() if last_run else None,
        "schedules_on": schedules_on,
    }
    if rule.metric == AlertMetric.CONSECUTIVE_FAILURES:
        last_ok = (await db.execute(
            select(func.max(_when())).where(*where, Run.status == RunStatus.SUCCESS))).scalar_one()
        streak = [*where, Run.status.in_(FAILED)] + ([_when() > last_ok] if last_ok else [])
        n, since = (await db.execute(select(func.count(), func.min(_when())).where(*streak))).one()
        ctx.update(in_a_row=n, failing_since=since.isoformat() if since else None,
                   last_success_at=last_ok.isoformat() if last_ok else None)
    return ctx


# ── Checking the rules ───────────────────────────────────────


@dataclass
class Notice:
    """Something to tell a rule's owner, by email (after the commit)."""
    to: str
    subject: str
    html: str


@dataclass
class Checked:
    fired: int = 0
    resolved: int = 0
    reminded: int = 0
    emails: list[Notice] = field(default_factory=list)


def muted(rule: AlertRule, now: datetime) -> bool:
    return bool(rule.muted_until and rule.muted_until > now)


async def check_all(db: AsyncSession, now: datetime) -> Checked:
    """Check every rule that is on (its owner active, on a paid plan: theirs,
    or for an organization's rule, the organization's). The caller commits."""
    from app.models.organization import Organization
    from app.models.user import User
    rows = (await db.execute(
        select(AlertRule, User.email)
        .join(User, AlertRule.user_id == User.id)
        .outerjoin(Organization, Organization.id == AlertRule.org_id)
        .where(AlertRule.is_active.is_(True), User.is_active.is_(True),
               func.coalesce(Organization.tier, User.tier) != "free"))).all()
    if not rows:
        return Checked()
    rule_ids = [r.id for r, _ in rows]
    open_rows = (await db.execute(
        select(AlertIncident).where(AlertIncident.rule_id.in_(rule_ids), AlertIncident.ended_at.is_(None)))).scalars()
    by_rule: dict[str, dict[str, AlertIncident]] = {}
    for inc in open_rows:
        by_rule.setdefault(inc.rule_id, {})[inc.agent_id or ""] = inc
    out = Checked()
    for rule, email in rows:
        try:
            async with db.begin_nested():
                await check_rule(db, rule, email, by_rule.get(rule.id, {}), now, out)
        except Exception:
            logger.warning("alert_check_failed rule=%s", rule.id, exc_info=True)
    return out


async def check_rule(db: AsyncSession, rule: AlertRule, email: str | None,
                     open_now: dict[str, AlertIncident], now: datetime, out: Checked) -> None:
    values = await measure(db, rule, now)
    ids = set(values) | set(open_now)
    agents = dict((await db.execute(
        select(Agent.id, Agent.name).where(Agent.id.in_(ids), Agent.is_active.is_(True)))).all()) if ids else {}
    quiet = muted(rule, now)
    streak = rule.metric == AlertMetric.CONSECUTIVE_FAILURES
    still_open = 0
    for agent_id, value in values.items():
        holds = value is not None and compare(value, rule.operator, rule.threshold)
        inc = open_now.get(agent_id)
        if not holds or agent_id not in agents:
            continue
        name = agents[agent_id]
        if inc is None:
            ctx = {"agent": name, **await context_of(db, rule, agent_id, now)}
            if streak:  # the whole streak, not only its last 30 days
                value = max(value, float(ctx.get("in_a_row") or 0))
            inc = AlertIncident(rule_id=rule.id, user_id=rule.user_id, org_id=rule.org_id, agent_id=agent_id,
                                started_at=now, value=value, peak=value, context=ctx)
            db.add(inc)
            await db.flush()
            rule.last_triggered_at = now
            if not quiet:
                _tell(db, rule, inc, email, AlertEventKind.STARTED, headline(rule, name, value), detail(ctx, rule.metric), now, out)
            out.fired += 1
            logger.info("alert_started rule=%s agent=%s value=%.2f", rule.id, agent_id, value)
        else:
            if streak:  # a streak only grows while it lasts
                value = max(value, inc.value)
            inc.value, inc.peak = value, _worse(rule, inc.peak, value)
            # Never told (it began while the rule was snoozed): told now it began.
            first = inc.last_notified_at is None
            due = first or bool(rule.remind_minutes) and now - inc.last_notified_at >= timedelta(minutes=rule.remind_minutes)
            if due and not quiet and not inc.muted:
                inc.context = {"agent": name, **await context_of(db, rule, agent_id, now)}
                if not first:
                    inc.reminders += 1
                _tell(db, rule, inc, email, AlertEventKind.STARTED if first else AlertEventKind.REMINDER,
                      headline(rule, name, value), detail(inc.context, rule.metric), now, out)
                out.reminded += 1
        values[agent_id] = value  # as told (a streak: the whole of it)
        still_open += 1
    # What no longer holds has ended (an agent deleted or out of reach: quietly).
    for agent_id, inc in open_now.items():
        value = values.get(agent_id)
        if agent_id in agents and value is not None and compare(value, rule.operator, rule.threshold):
            continue
        inc.ended_at = now
        if value is not None:
            inc.value = value
        name = agents.get(agent_id)
        if name and rule.notify_resolved and not quiet and inc.last_notified_at is not None:
            took = _duration(now - inc.started_at)
            _tell(db, rule, inc, email, AlertEventKind.RESOLVED, f"{name}: back to normal",
                  f"{rule.name}: it held for {took}.", now, out)
        out.resolved += 1
        logger.info("alert_resolved rule=%s agent=%s", rule.id, agent_id)
    measured = [v for v in values.values() if v is not None]
    rule.state = AlertState.FIRING if still_open else AlertState.OK if measured else AlertState.QUIET
    rule.last_value = (max(measured) if rule.operator in ("gt", "gte") else min(measured)) if measured else None
    rule.last_checked_at = now


def _worse(rule: AlertRule, a: float, b: float) -> float:
    return max(a, b) if rule.operator in ("gt", "gte") else min(a, b)


def _duration(d: timedelta) -> str:
    mins = int(d.total_seconds() // 60)
    if mins < 60:
        return f"{max(mins, 1)} min"
    if mins < 2880:
        return f"{mins // 60} h"
    return f"{mins // 1440} days"


def _tell(db: AsyncSession, rule: AlertRule, inc: AlertIncident, email: str | None, kind: str,
          title: str, body: str, now: datetime, out: Checked) -> None:
    """An alert: its record, a notification in the app, an email."""
    from html import escape

    from app.config import get_settings
    from app.models.notification import Notification
    db.add(AlertEvent(rule_id=rule.id, user_id=rule.user_id, agent_id=inc.agent_id, incident_id=inc.id, kind=kind,
                      metric=rule.metric, operator=rule.operator, threshold=rule.threshold,
                      metric_value=inc.value, message=f"{title}. {body}".strip() if body else title))
    inc.last_notified_at = now
    if rule.channel_in_app:
        db.add(Notification(user_id=rule.user_id, agent_id=inc.agent_id, link=f"/alerts?incident={inc.id}",
                            event="alert_resolved" if kind == AlertEventKind.RESOLVED else "alert_triggered",
                            title=title[:200], body=body or rule.name))
    if rule.channel_email and email:
        url = f"{get_settings().FRONTEND_URL}/alerts?incident={inc.id}"
        word = {AlertEventKind.STARTED: "Alert", AlertEventKind.REMINDER: "Still on",
                AlertEventKind.RESOLVED: "Resolved"}[kind]
        color = "#047857" if kind == AlertEventKind.RESOLVED else "#b91c1c"
        html = f"""
        <div style="font-family:-apple-system,sans-serif;max-width:520px;margin:0 auto;color:#0f172a">
          <p style="margin:0;font-size:12px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:{color}">{word}</p>
          <h2 style="margin:6px 0 8px;font-size:20px">{escape(title)}</h2>
          <p style="margin:0;color:#334155">{escape(body)}</p>
          <p style="margin:6px 0 0;font-size:13px;color:#475569">Rule: {escape(rule.name)}</p>
          <p style="margin-top:20px">
            <a href="{escape(url)}" style="display:inline-block;padding:10px 18px;background:#1d4ed8;color:#fff;border-radius:8px;text-decoration:none">Open in Heedpilot</a>
          </p>
        </div>"""
        out.emails.append(Notice(email, f"Heedpilot {word}: {title}"[:200], html))


async def close_open(db: AsyncSession, rule_id: str, now: datetime) -> None:
    """End a rule's open incidents without telling anyone (it was turned off,
    or now measures something else)."""
    from sqlalchemy import update
    await db.execute(update(AlertIncident).where(AlertIncident.rule_id == rule_id, AlertIncident.ended_at.is_(None))
                     .values(ended_at=now))


# ── A preview: the rule over the last 30 days ────────────────


@dataclass
class _Run:
    agent_id: str
    status: str
    created: datetime
    ended: datetime
    duration_ms: int | None
    credits: float
    cost: float
    flagged: bool = False


def simulate(runs: Iterable[_Run], *, metric: str, operator: str, threshold: float, window_minutes: int,
             min_runs: int, start: datetime, end: datetime, agent_ids: Iterable[str] = ()) -> dict[str, list[list]]:
    """Where the rule would have held between *start* and *end*: per agent,
    its incidents as [began, ended or None]. A streak by run (it begins with
    the run that makes it long enough, ends with a success); a windowed metric
    checked every so often, as the beat task checks it."""
    by_agent: dict[str, list[_Run]] = {a: [] for a in agent_ids}
    for r in runs:
        by_agent.setdefault(r.agent_id, []).append(r)
    out: dict[str, list[list]] = {}
    for agent, rs in by_agent.items():
        incidents: list[list] = []
        if metric == AlertMetric.CONSECUTIVE_FAILURES:
            streak = 0
            for r in sorted((r for r in rs if r.status in FINISHED), key=lambda r: r.ended):
                if r.status == RunStatus.SUCCESS:
                    streak = 0
                    if incidents and incidents[-1][1] is None:
                        incidents[-1][1] = r.ended
                    continue
                streak += 1
                if compare(streak, operator, threshold) and not (incidents and incidents[-1][1] is None):
                    incidents.append([r.ended, None])
        else:
            window = DAY if metric in SPENDING else timedelta(minutes=window_minutes)
            step = min(timedelta(minutes=30), window)
            rs = sorted(rs, key=lambda r: r.created)
            times = [r.created for r in rs]
            sums = _prefix(rs)
            t = start
            while t <= end:
                lo, hi = bisect.bisect_right(times, t - window), bisect.bisect_right(times, t)
                value = _value(metric, [b - a for a, b in zip(sums[lo], sums[hi])], min_runs)
                holds = value is not None and compare(value, operator, threshold)
                is_open = bool(incidents and incidents[-1][1] is None)
                if holds and not is_open:
                    incidents.append([t, None])
                elif not holds and is_open:
                    incidents[-1][1] = t
                t += step
        if incidents:
            out[agent] = incidents
    return out


def _prefix(rs: list[_Run]) -> list[tuple]:
    """Running totals, so any span of runs sums in O(1): runs, finished,
    failed, duration total and count, credits, cost, flagged by guardrails."""
    out = [(0, 0, 0, 0, 0, 0.0, 0.0, 0)]
    for r in rs:
        n, done, failed, dur, dur_n, credits, cost, flags = out[-1]
        fin = r.status in FINISHED
        has_d = fin and r.duration_ms is not None
        out.append((n + 1, done + fin, failed + (r.status in FAILED), dur + (r.duration_ms if has_d else 0),
                    dur_n + has_d, credits + r.credits, cost + r.cost, flags + r.flagged))
    return out


def _value(metric: str, span: list, min_runs: int) -> float | None:
    n, done, failed, dur, dur_n, credits, cost, flags = span
    if metric == AlertMetric.RUN_COUNT:
        return float(n)
    if metric == AlertMetric.GUARDRAIL_FLAGS:
        return float(flags)
    if metric == AlertMetric.CREDITS_PER_DAY:
        return float(credits)
    if metric == AlertMetric.COST_PER_DAY:
        return float(cost)
    if metric == AlertMetric.ERROR_RATE:
        return 100.0 * failed / done if done >= max(min_runs, 1) else None
    if metric == AlertMetric.AVG_DURATION:
        return dur / dur_n if dur_n else None
    return None


async def preview(db: AsyncSession, rule: AlertRule, now: datetime) -> dict:
    """The (unsaved) rule over the last 30 days: how many incidents it would
    have opened, which agents, whether one would be open now, and the runs it
    counted."""
    start = now - LOOKBACK
    window = DAY if rule.metric in SPENDING else timedelta(minutes=rule.window_minutes)
    rows = (await db.execute(
        select(Run.agent_id, Run.status, Run.created_at, Run.completed_at, Run.duration_ms,
               Run.credits_used, Run.total_cost,
               flagged_sql() if rule.metric == AlertMetric.GUARDRAIL_FLAGS else literal(False))
        .where(*counted(rule, spending=rule.metric in SPENDING), Run.created_at >= start - window)
        .order_by(Run.created_at).limit(PREVIEW_MAX_RUNS))).all()
    runs = [_Run(a, s, c, e or c, d, float(cr or 0), float(co or 0), bool(fl)) for a, s, c, e, d, cr, co, fl in rows]
    found = simulate(runs, metric=rule.metric, operator=rule.operator, threshold=rule.threshold,
                     window_minutes=rule.window_minutes, min_runs=rule.min_runs, start=start, end=now,
                     agent_ids=[rule.agent_id] if rule.agent_id else ())
    names = dict((await db.execute(select(Agent.id, Agent.name).where(Agent.id.in_(list(found))))).all()) if found else {}
    agents = sorted(({"agent_id": a, "agent_name": names.get(a), "incidents": len(incs),
                      "open": incs[-1][1] is None, "first": incs[0][0].isoformat(),
                      # when the one still open began (the replay's start, if it held all along)
                      "since": incs[-1][0].isoformat() if incs[-1][1] is None else None}
                     for a, incs in found.items()),
                    key=lambda x: (-x["incidents"], x["agent_name"] or ""))
    in_period = [r for r in runs if r.created >= start]
    return {
        "incidents": sum(x["incidents"] for x in agents),
        "open_now": sum(1 for x in agents if x["open"]),
        "agents": agents[:5],
        "agent_count": len(agents),
        "runs": len(in_period),
        "failed": sum(1 for r in in_period if r.status in FAILED),
        "capped": len(rows) >= PREVIEW_MAX_RUNS,
    }


# ── What the page shows besides ──────────────────────────────


async def unwatched(db: AsyncSession, user_id: str, org_id: str | None, now: datetime, limit: int = 3) -> list[dict]:
    """The busiest agents of the space (10+ runs in 30 days) no rule of yours
    names — a rule on every agent watches them only for that one thing."""
    probe = AlertRule(user_id=user_id, org_id=org_id, agent_id=None, metric=AlertMetric.RUN_COUNT)
    named = select(AlertRule.agent_id).where(AlertRule.user_id == user_id, AlertRule.agent_id.is_not(None))
    rows = (await db.execute(
        select(Run.agent_id, Agent.name, func.count().label("n"), func.count(case((Run.status.in_(FAILED), 1))))
        .join(Agent, Agent.id == Run.agent_id)
        .where(*counted(probe), Run.created_at >= now - LOOKBACK, Run.agent_id.not_in(named))
        .group_by(Run.agent_id, Agent.name).having(func.count() >= 10)
        .order_by(func.count().desc(), Agent.name).limit(limit))).all()
    return [{"agent_id": a, "agent_name": n, "runs": c, "failed": f} for a, n, c, f in rows]


async def last_runs(db: AsyncSession, user_id: str, org_id: str | None, rules: list[AlertRule]) -> dict[str, datetime | None]:
    """When each rule's agent last ran (a run it counts); for a rule on every
    agent, the latest of its space. Two queries, whatever the number of rules."""
    probe = AlertRule(user_id=user_id, org_id=org_id, agent_id=None, metric=AlertMetric.RUN_COUNT)
    agent_ids = {r.agent_id for r in rules if r.agent_id}
    by_agent = dict((await db.execute(
        select(Run.agent_id, func.max(Run.created_at)).where(*counted(probe), Run.agent_id.in_(agent_ids))
        .group_by(Run.agent_id))).all()) if agent_ids else {}
    latest = (await db.execute(select(func.max(Run.created_at)).where(*counted(probe)))).scalar_one() \
        if any(r.agent_id is None for r in rules) else None
    return {r.id: by_agent.get(r.agent_id) if r.agent_id else latest for r in rules}
