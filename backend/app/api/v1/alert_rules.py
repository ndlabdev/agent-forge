import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, select, func, case, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent_access import Access, accessible_agents
from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.rate_limit import check_rate_limit
from app.models.agent import Agent
from app.models.alert_rule import AlertEvent, AlertRule
from app.models.user import User
from app.schemas.alert_rule import (
    AlertEventOut,
    AlertRuleCreate,
    AlertRuleOut,
    AlertRuleUpdate,
)
from app.utils.pagination import encode_cursor, decode_cursor

logger = logging.getLogger(__name__)

router = APIRouter()

_MAX_RULES_PER_USER = 20


def _rule_out(rule: AlertRule, agent_name: str | None = None) -> dict:
    out = AlertRuleOut.model_validate(rule).model_dump()
    out["agent_name"] = agent_name
    return out


def _event_out(event: AlertEvent, rule_name: str | None = None, agent_name: str | None = None) -> dict:
    out = AlertEventOut.model_validate(event).model_dump()
    out["rule_name"] = rule_name
    out["agent_name"] = agent_name
    return out


# ── Rules CRUD ─────────────────────────────────────────────────


@router.get("/rules", summary="List alert rules")
async def list_rules(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    agent_id: str | None = Query(default=None, max_length=64, description="Only the rules on this agent"),
) -> dict:
    where = [AlertRule.user_id == current_user.id]
    if agent_id:
        where.append(AlertRule.agent_id == agent_id)
    result = await db.execute(
        select(AlertRule, Agent.name)
        .outerjoin(Agent, AlertRule.agent_id == Agent.id)
        .where(*where)
        .order_by(AlertRule.created_at.desc())
        .limit(50)
    )
    rows = result.all()
    data = [_rule_out(rule, agent_name) for rule, agent_name in rows]
    return {"status": "success", "data": data}


@router.post("/rules", summary="Create alert rule", status_code=201)
async def create_rule(
    body: AlertRuleCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if current_user.tier == "free":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This feature requires a Pro or Business plan.",
        )

    # Check limit
    count_result = await db.execute(
        select(func.count()).select_from(AlertRule).where(AlertRule.user_id == current_user.id)
    )
    # Rate limit: 10 rule creations per hour
    await check_rate_limit(f"rl:alert_rule_create:{current_user.id}", limit=10, window_seconds=3600)

    if (count_result.scalar() or 0) >= _MAX_RULES_PER_USER:
        raise HTTPException(400, {"code": "RULE_LIMIT_EXCEEDED", "message": f"Maximum {_MAX_RULES_PER_USER} alert rules allowed"})

    # Validate agent belongs to user
    agent_name = None
    if body.agent_id:
        agent_result = await db.execute(
            select(Agent).where(Agent.id == body.agent_id, accessible_agents(current_user.id, Access.USE))
        )
        agent = agent_result.scalar_one_or_none()
        if not agent:
            raise HTTPException(404, {"code": "AGENT_NOT_FOUND", "message": "Agent not found"})
        agent_name = agent.name

    rule = AlertRule(user_id=current_user.id, **body.model_dump())
    db.add(rule)
    await db.commit()
    await db.refresh(rule)

    return {"status": "success", "data": _rule_out(rule, agent_name)}


@router.get("/rules/{rule_id}", summary="Get alert rule")
async def get_rule(
    rule_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(AlertRule, Agent.name)
        .outerjoin(Agent, AlertRule.agent_id == Agent.id)
        .where(AlertRule.id == rule_id, AlertRule.user_id == current_user.id)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(404, {"code": "RULE_NOT_FOUND", "message": "Alert rule not found"})

    rule, agent_name = row
    return {"status": "success", "data": _rule_out(rule, agent_name)}


@router.patch("/rules/{rule_id}", summary="Update alert rule")
async def update_rule(
    rule_id: str,
    body: AlertRuleUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        select(AlertRule).where(AlertRule.id == rule_id, AlertRule.user_id == current_user.id)
    )
    rule = result.scalar_one_or_none()
    if not rule:
        raise HTTPException(404, {"code": "RULE_NOT_FOUND", "message": "Alert rule not found"})

    updates = body.model_dump(exclude_unset=True)
    for key, val in updates.items():
        setattr(rule, key, val)

    await db.commit()

    # Re-fetch with agent name via JOIN
    result = await db.execute(
        select(AlertRule, Agent.name)
        .outerjoin(Agent, AlertRule.agent_id == Agent.id)
        .where(AlertRule.id == rule_id)
    )
    rule, agent_name = result.one()

    return {"status": "success", "data": _rule_out(rule, agent_name)}


@router.delete("/rules/{rule_id}", summary="Delete alert rule", status_code=204)
async def delete_rule(
    rule_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    result = await db.execute(
        select(AlertRule).where(AlertRule.id == rule_id, AlertRule.user_id == current_user.id)
    )
    rule = result.scalar_one_or_none()
    if not rule:
        raise HTTPException(404, {"code": "RULE_NOT_FOUND", "message": "Alert rule not found"})

    await db.delete(rule)
    await db.commit()


# ── Events (History) ───────────────────────────────────────────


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

    total_result = await db.execute(
        select(func.count()).select_from(AlertEvent).where(base_filter)
    )
    total = total_result.scalar() or 0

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
        query = query.where(
            or_(
                AlertEvent.created_at < cursor_ts,
                and_(AlertEvent.created_at == cursor_ts, AlertEvent.id < cursor_id),
            )
        )

    result = await db.execute(query)
    rows = result.all()

    has_more = len(rows) > limit
    items = rows[:limit]
    next_cursor = (
        encode_cursor(items[-1][0].created_at, items[-1][0].id)
        if has_more and items
        else None
    )

    data = [_event_out(event, rule_name, agent_name) for event, rule_name, agent_name in items]
    return {
        "status": "success",
        "data": data,
        "meta": {"next_cursor": next_cursor, "total": total},
    }


@router.get("/stats", summary="Get alert stats")
async def get_stats(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)

    # Single query: rule counts + event count via subquery
    rules_result = await db.execute(
        select(
            func.count().label("total_rules"),
            func.count(case((AlertRule.is_active.is_(True), 1))).label("active_rules"),
        ).where(AlertRule.user_id == current_user.id)
    )
    rules_row = rules_result.one()

    events_result = await db.execute(
        select(func.count()).select_from(AlertEvent)
        .where(AlertEvent.user_id == current_user.id, AlertEvent.created_at >= cutoff)
    )
    events_24h = events_result.scalar() or 0

    return {
        "status": "success",
        "data": {
            "total_rules": rules_row.total_rules,
            "active_rules": rules_row.active_rules,
            "events_24h": events_24h,
        }
    }
