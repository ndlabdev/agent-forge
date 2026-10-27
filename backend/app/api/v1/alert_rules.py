"""Alerts (docs/ALERTS_PLAN.md): rules you set, the incidents they open,
and what they told. The page follows the space selected in the app: rules are
yours, about the agents of that space (an agent's own Alerts tab asks by
agent, wherever it is)."""

import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core import alerts
from app.core.agent_access import Access, accessible_agents
from app.core.database import get_db
from app.core.rate_limit import check_rate_limit
from app.models.agent import Agent
from app.models.alert_rule import AlertEvent, AlertIncident, AlertRule
from app.models.user import User
from app.schemas.alert_rule import (
    AlertEventOut,
    AlertIncidentMute,
    AlertPreviewRequest,
    AlertRuleCreate,
    AlertRuleOut,
    AlertRuleUpdate,
    AlertSnooze,
    too_few_runs_on_every_agent,
)
from app.utils.pagination import decode_cursor, encode_cursor

logger = logging.getLogger(__name__)

router = APIRouter()

_MAX_RULES_PER_USER = 20


async def _space(db: AsyncSession, user: User):
    from app.core.dashboard import space_of
    return await space_of(db, user)


def _in_space(model, org_id: str | None):
    return model.org_id.is_(None) if org_id is None else model.org_id == org_id


async def _tier(db: AsyncSession, user: User, org_id: str | None) -> str:
    if org_id is None:
        return user.tier
    from app.models.organization import Organization
    return (await db.execute(select(Organization.tier).where(Organization.id == org_id))).scalar_one_or_none() or "free"


def _rule_out(rule: AlertRule, agent_name: str | None = None, **extra) -> dict:
    out = AlertRuleOut.model_validate(rule).model_dump()
    out["agent_name"] = agent_name
    out.update(extra)
    return out


def _event_out(event: AlertEvent, rule_name: str | None = None, agent_name: str | None = None) -> dict:
    out = AlertEventOut.model_validate(event).model_dump()
    out["rule_name"] = rule_name
    out["agent_name"] = agent_name
    return out


def _incident_out(inc: AlertIncident, rule: AlertRule, agent_name: str | None) -> dict:
    name = agent_name or (inc.context or {}).get("agent") or "An agent"
    migrated = bool((inc.context or {}).get("migrated"))
    return {
        "id": inc.id, "rule_id": inc.rule_id, "rule_name": rule.name, "agent_id": inc.agent_id, "agent_name": name,
        "metric": rule.metric, "operator": rule.operator, "threshold": rule.threshold,
        "window_minutes": rule.window_minutes,
        "started_at": inc.started_at, "ended_at": inc.ended_at, "value": inc.value, "peak": inc.peak,
        # Before incidents, an alert's own words; since, a line made from the
        # numbers — as they stand, or for one that ended, at their worst.
        "headline": (inc.context or {}).get("message") if migrated
        else alerts.headline(rule, name, inc.peak if inc.ended_at else inc.value),
        "detail": "" if migrated else alerts.detail(inc.context, rule.metric),
        "context": inc.context or {}, "migrated": migrated, "muted": inc.muted, "reminders": inc.reminders,
        "last_notified_at": inc.last_notified_at,
    }


def _not_migrated():
    """An incident since incidents began — not one made from older alerts."""
    return func.coalesce(AlertIncident.context["migrated"].astext, "false") != "true"


async def _owned_rule(db: AsyncSession, rule_id: str, user: User) -> AlertRule:
    rule = (await db.execute(select(AlertRule).where(AlertRule.id == rule_id, AlertRule.user_id == user.id)))\
        .scalar_one_or_none()
    if not rule:
        raise HTTPException(404, {"code": "RULE_NOT_FOUND", "message": "Alert rule not found"})
    return rule


async def _rules_out(db: AsyncSession, user: User, rules_rows: list) -> list[dict]:
    """Rules with their agent's name, open incidents and when their agent last ran."""
    rules = [r for r, _ in rules_rows]
    if not rules:
        return []
    open_n = dict((await db.execute(
        select(AlertIncident.rule_id, func.count()).where(
            AlertIncident.rule_id.in_([r.id for r in rules]), AlertIncident.ended_at.is_(None))
        .group_by(AlertIncident.rule_id))).all())
    last_run: dict = {}
    for org_id in {r.org_id for r in rules}:
        last_run.update(await alerts.last_runs(db, user.id, org_id, [r for r in rules if r.org_id == org_id]))
    return [_rule_out(r, name, open_incidents=open_n.get(r.id, 0), last_run_at=last_run.get(r.id))
            for r, name in rules_rows]


# ── Rules ───────────────────────────────────────────────────


@router.get("/rules", summary="List alert rules")
async def list_rules(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    agent_id: str | None = Query(default=None, max_length=64, description="Only the rules on this agent"),
) -> dict:
    """Your rules in the space selected in the app — or, with agent_id, your
    rules on that agent."""
    where = [AlertRule.user_id == current_user.id]
    if agent_id:
        where.append(AlertRule.agent_id == agent_id)
    else:
        where.append(_in_space(AlertRule, (await _space(db, current_user)).org_id))
    rows = (await db.execute(
        select(AlertRule, Agent.name)
        .outerjoin(Agent, AlertRule.agent_id == Agent.id)
        .where(*where)
        .order_by(AlertRule.created_at.desc())
        .limit(50)
    )).all()
    return {"status": "success", "data": await _rules_out(db, current_user, rows)}


@router.post("/rules", summary="Create alert rule", status_code=201)
async def create_rule(
    body: AlertRuleCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """A rule in the space selected in the app, on one of its agents or on
    each of them."""
    space = await _space(db, current_user)
    if await _tier(db, current_user, space.org_id) == "free":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This feature requires a Pro or Business plan.",
        )

    await check_rate_limit(f"rl:alert_rule_create:{current_user.id}", limit=10, window_seconds=3600)
    count = (await db.execute(
        select(func.count()).select_from(AlertRule).where(AlertRule.user_id == current_user.id))).scalar() or 0
    if count >= _MAX_RULES_PER_USER:
        raise HTTPException(400, {"code": "RULE_LIMIT_EXCEEDED", "message": f"Maximum {_MAX_RULES_PER_USER} alert rules allowed"})

    agent_name = None
    if body.agent_id:
        agent = (await db.execute(
            select(Agent).where(Agent.id == body.agent_id, Agent.is_active.is_(True),
                                accessible_agents(current_user.id, Access.USE))
        )).scalar_one_or_none()
        if not agent:
            raise HTTPException(404, {"code": "AGENT_NOT_FOUND", "message": "Agent not found"})
        if agent.org_id != space.org_id:
            raise HTTPException(400, {"code": "AGENT_NOT_IN_SPACE",
                                      "message": "That agent is in another space: switch to it first"})
        agent_name = agent.name

    rule = AlertRule(user_id=current_user.id, org_id=space.org_id, **body.model_dump())
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    return {"status": "success", "data": _rule_out(rule, agent_name, open_incidents=0, last_run_at=None)}


@router.post("/rules/preview", summary="What a rule would have done in the last 30 days")
async def preview_rule(
    body: AlertPreviewRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The rule, unsaved, replayed on the last 30 days of runs in the space
    selected in the app: the incidents it would have opened, and on which agents."""
    await check_rate_limit(f"rl:alert_preview:{current_user.id}", limit=30, window_seconds=60)
    space = await _space(db, current_user)
    if body.agent_id:
        ok = (await db.execute(select(Agent.id).where(
            Agent.id == body.agent_id, _in_space(Agent, space.org_id),
            accessible_agents(current_user.id, Access.USE)))).scalar_one_or_none()
        if not ok:
            raise HTTPException(404, {"code": "AGENT_NOT_FOUND", "message": "Agent not found"})
    probe = AlertRule(user_id=current_user.id, org_id=space.org_id, **body.model_dump())
    return {"status": "success", "data": await alerts.preview(db, probe, datetime.now(timezone.utc))}


@router.get("/rules/{rule_id}", summary="Get alert rule")
async def get_rule(
    rule_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (await db.execute(
        select(AlertRule, Agent.name)
        .outerjoin(Agent, AlertRule.agent_id == Agent.id)
        .where(AlertRule.id == rule_id, AlertRule.user_id == current_user.id)
    )).one_or_none()
    if not row:
        raise HTTPException(404, {"code": "RULE_NOT_FOUND", "message": "Alert rule not found"})
    return {"status": "success", "data": (await _rules_out(db, current_user, [row]))[0]}


@router.patch("/rules/{rule_id}", summary="Update alert rule")
async def update_rule(
    rule_id: str,
    body: AlertRuleUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """What it measures and on which agent stay; the rest changes. Turned
    off, its open incidents end without a word."""
    rule = await _owned_rule(db, rule_id, current_user)
    updates = body.model_dump(exclude_unset=True)
    if too_few_runs_on_every_agent(rule.metric, updates.get("operator", rule.operator), rule.agent_id):
        raise HTTPException(422, {"code": "NEEDS_AN_AGENT",
                                  "message": "A rule on too few runs watches one agent"})
    for key, val in updates.items():
        setattr(rule, key, val)
    if updates.get("is_active") is False:
        await alerts.close_open(db, rule.id, datetime.now(timezone.utc))
        rule.state = "quiet"
    await db.commit()
    return await get_rule(rule_id, current_user, db)


@router.post("/rules/{rule_id}/snooze", summary="Snooze an alert rule")
async def snooze_rule(
    rule_id: str,
    body: AlertSnooze,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Tell nothing for a while (its incidents are still kept); 0 wakes it."""
    rule = await _owned_rule(db, rule_id, current_user)
    rule.muted_until = datetime.now(timezone.utc) + timedelta(minutes=body.minutes) if body.minutes else None
    await db.commit()
    return await get_rule(rule_id, current_user, db)


@router.delete("/rules/{rule_id}", summary="Delete alert rule", status_code=204)
async def delete_rule(
    rule_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    rule = await _owned_rule(db, rule_id, current_user)
    await db.delete(rule)
    await db.commit()


# ── Incidents ───────────────────────────────────────────────


@router.get("/incidents", summary="List alert incidents")
async def list_incidents(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    state: str = Query(default="all", pattern="^(open|ended|all)$"),
    agent_id: str | None = Query(default=None, max_length=64),
    rule_id: str | None = Query(default=None, max_length=64),
    since_incidents: bool = Query(default=False, description="Leave out those made from the alerts sent before incidents"),
    cursor: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=20, ge=1, le=50),
) -> dict:
    """Your rules' incidents in the space selected in the app (or about one
    agent, wherever): open ones first, then newest first."""
    where = [AlertIncident.user_id == current_user.id]
    if agent_id:
        where.append(AlertIncident.agent_id == agent_id)
    else:
        where.append(_in_space(AlertIncident, (await _space(db, current_user)).org_id))
    if rule_id:
        where.append(AlertIncident.rule_id == rule_id)
    if since_incidents:
        where.append(_not_migrated())
    if state == "open":
        where.append(AlertIncident.ended_at.is_(None))
    elif state == "ended":
        where.append(AlertIncident.ended_at.is_not(None))
    open_first = case((AlertIncident.ended_at.is_(None), 0), else_=1)
    query = (select(AlertIncident, AlertRule, Agent.name)
             .join(AlertRule, AlertRule.id == AlertIncident.rule_id)
             .outerjoin(Agent, Agent.id == AlertIncident.agent_id)
             .where(*where)
             .order_by(open_first, AlertIncident.started_at.desc(), AlertIncident.id.desc())
             .limit(limit + 1))
    if cursor:
        # Pages go on within the ended ones (the open ones fit the first page).
        ts, cid = decode_cursor(cursor)
        query = query.where(AlertIncident.ended_at.is_not(None), or_(
            AlertIncident.started_at < ts, and_(AlertIncident.started_at == ts, AlertIncident.id < cid)))
    rows = (await db.execute(query)).all()
    more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = encode_cursor(rows[-1][0].started_at, rows[-1][0].id) if more and rows else None
    total = (await db.execute(select(func.count()).select_from(AlertIncident).where(*where))).scalar_one()
    return {"status": "success", "data": [_incident_out(i, r, n) for i, r, n in rows],
            "meta": {"next_cursor": next_cursor, "total": total}}


@router.get("/incidents/{incident_id}", summary="Get an alert incident")
async def get_incident(
    incident_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """An incident, and what was told along the way."""
    row = (await db.execute(
        select(AlertIncident, AlertRule, Agent.name)
        .join(AlertRule, AlertRule.id == AlertIncident.rule_id)
        .outerjoin(Agent, Agent.id == AlertIncident.agent_id)
        .where(AlertIncident.id == incident_id, AlertIncident.user_id == current_user.id))).one_or_none()
    if not row:
        raise HTTPException(404, {"code": "INCIDENT_NOT_FOUND", "message": "Alert incident not found"})
    inc, rule, name = row
    told = (await db.execute(
        select(AlertEvent.kind, AlertEvent.created_at, AlertEvent.message)
        .where(AlertEvent.incident_id == inc.id).order_by(AlertEvent.created_at.desc()).limit(50))).all()
    return {"status": "success", "data": {**_incident_out(inc, rule, name),
                                          "told": [{"kind": k, "at": t, "message": m} for k, t, m in told]}}


@router.post("/incidents/{incident_id}/mute", summary="Stop or resume reminders of an incident")
async def mute_incident(
    incident_id: str,
    body: AlertIncidentMute,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Muted, an incident reminds no more; you still hear when it ends."""
    inc = (await db.execute(select(AlertIncident).where(
        AlertIncident.id == incident_id, AlertIncident.user_id == current_user.id))).scalar_one_or_none()
    if not inc:
        raise HTTPException(404, {"code": "INCIDENT_NOT_FOUND", "message": "Alert incident not found"})
    inc.muted = body.muted
    await db.commit()
    return await get_incident(incident_id, current_user, db)


# ── The page at a glance ────────────────────────────────────


@router.get("/summary", summary="Alerts at a glance")
async def get_summary(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """In the space selected in the app: open incidents, your rules (and how
    many are on), and the busiest agents no rule of yours names."""
    space = await _space(db, current_user)
    rules = (await db.execute(
        select(func.count(), func.count(case((AlertRule.is_active.is_(True), 1))))
        .where(AlertRule.user_id == current_user.id, _in_space(AlertRule, space.org_id)))).one()
    open_n = (await db.execute(select(func.count()).select_from(AlertIncident).where(
        AlertIncident.user_id == current_user.id, _in_space(AlertIncident, space.org_id),
        AlertIncident.ended_at.is_(None)))).scalar_one()
    # The alerts sent before incidents, put together per rule (Q2).
    before = (await db.execute(
        select(AlertRule.id, AlertRule.name, func.count(), func.sum(AlertIncident.reminders + 1),
               func.min(AlertIncident.started_at), func.max(AlertIncident.ended_at))
        .join(AlertRule, AlertRule.id == AlertIncident.rule_id)
        .where(AlertIncident.user_id == current_user.id, _in_space(AlertIncident, space.org_id), ~_not_migrated())
        .group_by(AlertRule.id, AlertRule.name).order_by(func.max(AlertIncident.ended_at).desc()))).all()
    return {"status": "success", "data": {
        "open_incidents": open_n, "rules": rules[0], "rules_on": rules[1],
        "before": [{"rule_id": i, "rule_name": n, "incidents": c, "alerts": a, "first": f, "last": la}
                   for i, n, c, a, f, la in before],
        "unwatched": await alerts.unwatched(db, current_user.id, space.org_id, datetime.now(timezone.utc)),
        "tier": await _tier(db, current_user, space.org_id),
    }}


# ── What was told (an agent's Alerts tab) ───────────────────


@router.get("/events", summary="List alert events")
async def list_events(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    agent_id: str | None = Query(default=None, max_length=64, description="Only alerts about this agent"),
) -> dict:
    base_filter = AlertEvent.user_id == current_user.id
    if agent_id:
        base_filter = and_(base_filter, AlertEvent.agent_id == agent_id)

    total = (await db.execute(select(func.count()).select_from(AlertEvent).where(base_filter))).scalar() or 0
    query = (
        select(AlertEvent, AlertRule.name, Agent.name)
        .outerjoin(AlertRule, AlertEvent.rule_id == AlertRule.id)
        .outerjoin(Agent, AlertEvent.agent_id == Agent.id)
        .where(base_filter)
        .order_by(AlertEvent.created_at.desc(), AlertEvent.id.desc())
        .limit(limit + 1)
    )
    if cursor:
        cursor_ts, cursor_id = decode_cursor(cursor)
        query = query.where(or_(
            AlertEvent.created_at < cursor_ts,
            and_(AlertEvent.created_at == cursor_ts, AlertEvent.id < cursor_id),
        ))
    rows = (await db.execute(query)).all()
    has_more = len(rows) > limit
    items = rows[:limit]
    next_cursor = encode_cursor(items[-1][0].created_at, items[-1][0].id) if has_more and items else None
    return {
        "status": "success",
        "data": [_event_out(event, rule_name, agent_name) for event, rule_name, agent_name in items],
        "meta": {"next_cursor": next_cursor, "total": total},
    }


@router.get("/stats", summary="Get alert stats")
async def get_stats(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    rules_row = (await db.execute(
        select(
            func.count().label("total_rules"),
            func.count(case((AlertRule.is_active.is_(True), 1))).label("active_rules"),
        ).where(AlertRule.user_id == current_user.id)
    )).one()
    events_24h = (await db.execute(
        select(func.count()).select_from(AlertEvent)
        .where(AlertEvent.user_id == current_user.id, AlertEvent.created_at >= cutoff)
    )).scalar() or 0
    open_n = (await db.execute(select(func.count()).select_from(AlertIncident).where(
        AlertIncident.user_id == current_user.id, AlertIncident.ended_at.is_(None)))).scalar_one()
    return {"status": "success", "data": {
        "total_rules": rules_row.total_rules, "active_rules": rules_row.active_rules,
        "events_24h": events_24h, "open_incidents": open_n,
    }}

