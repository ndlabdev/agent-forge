import logging
import secrets
from datetime import datetime, timezone

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_owned_agent
from app.config import get_settings
from app.core import webhooks
from app.core.agent_access import can_use_agent
from app.core.database import get_db
from app.core.rate_limit import check_rate_limit, webhook_regenerate_rate_limit, webhook_test_rate_limit
from app.models.agent import Agent
from app.models.agent_webhook import AgentWebhook
from app.models.organization import Organization
from app.models.user import User
from app.models.webhook_delivery import WebhookDelivery
from app.schemas.responses import RunResponse, WebhookResponse
from app.schemas.run import RunOut
from app.schemas.webhook import WebhookTestRequest, WebhookTriggerRequest, WebhookUpdate
from app.schemas.webhook_delivery import WebhookDeliveryOut
from app.tools import _ssrf
from app.utils.crypto import decrypt_api_key_async, encrypt_api_key

logger = logging.getLogger(__name__)
settings = get_settings()

# ── Management router (authenticated, under /agents) ──────────

management_router = APIRouter()



def _webhook_out(webhook: AgentWebhook) -> dict:
    return {
        "id": webhook.id,
        "agent_id": webhook.agent_id,
        "trigger_token": webhook.trigger_token,
        "trigger_url": f"/api/v1/webhooks/{webhook.trigger_token}/trigger",
        "callback_url": webhook.callback_url,
        "callback_secret_hint": webhook.callback_secret_hint,
        "events": webhook.events,
        "is_active": webhook.is_active,
        "last_triggered_at": webhook.last_triggered_at,
        "last_callback_at": webhook.last_callback_at,
        "total_triggers": webhook.total_triggers,
        "created_at": webhook.created_at,
        "updated_at": webhook.updated_at,
        "sources": webhook.sources or webhooks.DEFAULT_SOURCES,
        "consecutive_failures": webhook.consecutive_failures or 0,
        "callback_paused_reason": webhook.callback_paused_reason,
    }


@management_router.get(
    "/{agent_id}/webhooks",
    summary="Get webhook config for an agent",
    response_model=WebhookResponse,
)
async def get_webhook(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_owned_agent(agent_id, current_user.id, db)

    result = await db.execute(
        select(AgentWebhook).where(
            and_(
                AgentWebhook.agent_id == agent_id,
                AgentWebhook.user_id == current_user.id,
            )
        )
    )
    webhook = result.scalar_one_or_none()
    # Looking makes nothing: a trigger URL exists only once it is enabled.
    return {"status": "success", "data": _webhook_out(webhook) if webhook else None}


def _require_paid(user: User) -> None:
    if user.tier == "free":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "PLAN_REQUIRED", "message": "Webhooks require a Pro or Business plan."},
        )


@management_router.post(
    "/{agent_id}/webhooks/enable",
    summary="Enable the agent's webhook (creates its trigger URL the first time)",
    response_model=WebhookResponse,
)
async def enable_webhook(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    _require_paid(current_user)
    await get_owned_agent(agent_id, current_user.id, db)
    webhook = await _own_webhook(db, agent_id, current_user.id)
    if webhook is None:
        webhook = AgentWebhook(agent_id=agent_id, user_id=current_user.id, trigger_token=secrets.token_urlsafe(32))
        db.add(webhook)
    webhook.is_active = True
    await db.commit()
    await db.refresh(webhook)
    return {"status": "success", "data": _webhook_out(webhook)}


async def _own_webhook(db: AsyncSession, agent_id: str, user_id: str) -> AgentWebhook | None:
    return (await db.execute(select(AgentWebhook).where(
        AgentWebhook.agent_id == agent_id, AgentWebhook.user_id == user_id))).scalar_one_or_none()


@management_router.put(
    "/{agent_id}/webhooks",
    summary="Update webhook config for an agent",
    response_model=WebhookResponse,
)
async def update_webhook(
    agent_id: str,
    body: WebhookUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    _require_paid(current_user)
    await get_owned_agent(agent_id, current_user.id, db)
    webhook = await _own_webhook(db, agent_id, current_user.id)
    if webhook is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "WEBHOOK_NOT_FOUND", "message": "Enable the webhook first"},
        )

    updates = body.model_dump(exclude_unset=True)

    if "callback_url" in updates:
        if updates["callback_url"]:
            try:
                await _ssrf.check_ssrf(str(updates["callback_url"]))
            except ValueError:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, {
                    "code": "CALLBACK_URL_BLOCKED",
                    "message": "That URL can't receive callbacks (it doesn't resolve, or points inside a private network)",
                }) from None
        webhook.callback_url = str(updates["callback_url"]) if updates["callback_url"] else None

    if "callback_secret" in updates:
        raw_secret = updates["callback_secret"]
        if raw_secret:
            webhook.callback_secret = encrypt_api_key(raw_secret)
            webhook.callback_secret_hint = f"...{raw_secret[-4:]}"
        else:
            webhook.callback_secret = None
            webhook.callback_secret_hint = None

    if updates.get("events") is not None:
        webhook.events = updates["events"]

    if "is_active" in updates and updates["is_active"] is not None:
        webhook.is_active = updates["is_active"]

    if updates.get("sources") is not None:
        webhook.sources = updates["sources"]

    # Saving the webhook turns a paused callback back on, with a fresh count.
    webhook.callback_paused_reason = None
    webhook.consecutive_failures = 0

    await db.commit()
    await db.refresh(webhook)

    return {"status": "success", "data": _webhook_out(webhook)}


@management_router.post(
    "/{agent_id}/webhooks/regenerate",
    summary="Regenerate webhook trigger token",
    response_model=WebhookResponse,
)
async def regenerate_token(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(webhook_regenerate_rate_limit),
) -> dict:
    await get_owned_agent(agent_id, current_user.id, db)

    result = await db.execute(
        select(AgentWebhook).where(
            and_(
                AgentWebhook.agent_id == agent_id,
                AgentWebhook.user_id == current_user.id,
            )
        )
    )
    webhook = result.scalar_one_or_none()
    if not webhook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "WEBHOOK_NOT_FOUND", "message": "Webhook not found"},
        )

    webhook.trigger_token = secrets.token_urlsafe(32)
    await db.commit()
    await db.refresh(webhook)

    return {"status": "success", "data": _webhook_out(webhook)}


@management_router.post(
    "/{agent_id}/webhooks/test",
    summary="Send test callback to configured URL",
)
async def test_webhook(
    agent_id: str,
    body: WebhookTestRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _rl: None = Depends(webhook_test_rate_limit),
) -> dict:
    await get_owned_agent(agent_id, current_user.id, db)

    result = await db.execute(
        select(AgentWebhook).where(
            and_(
                AgentWebhook.agent_id == agent_id,
                AgentWebhook.user_id == current_user.id,
            )
        )
    )
    webhook = result.scalar_one_or_none()

    # Use URL from request body (unsaved form) or fall back to saved DB URL
    test_url = str(body.callback_url) if body and body.callback_url else None
    target_url = test_url or (webhook.callback_url if webhook else None)

    if not target_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_CALLBACK_URL", "message": "No callback URL configured"},
        )

    if not webhook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "WEBHOOK_NOT_FOUND", "message": "Webhook not found"},
        )

    # Sent the way a run's callback is (core/webhooks.py): what passes here works for real.
    payload = webhooks.test_payload(agent_id)
    body = webhooks.encode(payload)
    secret = await decrypt_api_key_async(webhook.callback_secret) if webhook.callback_secret else None
    headers = webhooks.signed_headers(secret, body, None)
    sent = await webhooks.post(target_url, body, headers)
    status_code, delivered, error_msg = sent.status_code, sent.ok, sent.error
    duration_ms, response_body, has_signature = sent.duration_ms, sent.response_text, secret is not None

    # Record delivery in log — don't let DB failure mask the test result
    try:
        delivery = WebhookDelivery(
            webhook_id=webhook.id,
            run_id=None,
            event="test",
            url=target_url[:2048],
            status_code=status_code,
            success=delivered,
            error_message=error_msg,
            duration_ms=duration_ms,
        )
        db.add(delivery)

        if delivered:
            webhook.last_callback_at = datetime.now(timezone.utc)

        await db.commit()
    except Exception:
        logger.warning("Failed to record test delivery for webhook %s", webhook.id, exc_info=True)
        await db.rollback()

    return {
        "status": "success",
        "data": {
            "status_code": status_code,
            "delivered": delivered,
            "error": error_msg,
            "duration_ms": duration_ms,
            "request_payload": payload,
            "response_body": response_body,
            "has_signature": has_signature,
        },
    }


@management_router.get(
    "/{agent_id}/webhooks/deliveries",
    summary="List webhook delivery attempts",
)
async def list_deliveries(
    agent_id: str,
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return paginated delivery log entries for an agent's webhook."""
    from app.utils.pagination import decode_cursor, encode_cursor

    await get_owned_agent(agent_id, current_user.id, db)

    result = await db.execute(
        select(AgentWebhook.id).where(
            and_(AgentWebhook.agent_id == agent_id, AgentWebhook.user_id == current_user.id)
        )
    )
    webhook_id = result.scalar_one_or_none()
    if not webhook_id:
        return {"status": "success", "data": [], "meta": {"next_cursor": None, "total": 0}}

    total = None
    if not cursor:
        total = (await db.execute(
            select(func.count()).select_from(WebhookDelivery).where(WebhookDelivery.webhook_id == webhook_id)
        )).scalar() or 0

    query = (
        select(WebhookDelivery)
        .where(WebhookDelivery.webhook_id == webhook_id)
        .order_by(WebhookDelivery.created_at.desc(), WebhookDelivery.id.desc())
        .limit(limit + 1)
    )

    if cursor:
        cursor_ts, cursor_id = decode_cursor(cursor)
        query = query.where(
            sa.or_(
                WebhookDelivery.created_at < cursor_ts,
                sa.and_(WebhookDelivery.created_at == cursor_ts, WebhookDelivery.id < cursor_id),
            )
        )

    rows = (await db.execute(query)).scalars().all()
    has_more = len(rows) > limit
    items = rows[:limit]
    next_cursor = encode_cursor(items[-1].created_at, items[-1].id) if has_more and items else None

    return {
        "status": "success",
        "data": [WebhookDeliveryOut.model_validate(d).model_dump() for d in items],
        "meta": {"next_cursor": next_cursor, "total": total},
    }


@management_router.post(
    "/{agent_id}/webhooks/deliveries/{delivery_id}/resend",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Send a run's callback again",
)
async def resend_delivery(
    agent_id: str,
    delivery_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _rl: None = Depends(webhook_test_rate_limit),
) -> dict:
    """A new delivery of the same run's end, to the callback as it is now."""
    await get_owned_agent(agent_id, current_user.id, db)
    webhook = await _own_webhook(db, agent_id, current_user.id)
    delivery = None
    if webhook is not None:
        delivery = (await db.execute(select(WebhookDelivery).where(
            WebhookDelivery.id == delivery_id, WebhookDelivery.webhook_id == webhook.id))).scalar_one_or_none()
    if delivery is None or delivery.run_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "DELIVERY_NOT_FOUND", "message": "Delivery not found"})
    if not webhook.is_active or not webhook.callback_url:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {"code": "CALLBACK_OFF", "message": "The callback is off"})
    new_id = await webhooks.resend(db, webhook, delivery)
    await db.commit()
    await webhooks.enqueue(new_id)
    return {"status": "success", "data": {"id": new_id}}


# ── Trigger router (no auth — token-based, under /webhooks) ──

trigger_router = APIRouter()


@trigger_router.post(
    "/{token}/trigger",
    status_code=status.HTTP_201_CREATED,
    summary="Trigger an agent run via webhook token",
    response_model=RunResponse,
)
async def trigger_run(
    token: str,
    body: WebhookTriggerRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Start a run of the webhook's agent, as the person whose webhook it is —
    with every check a run of theirs has (plan, credits of the right pool,
    runs at once), and only while they may still use the agent."""
    await check_rate_limit(f"rl:webhook:{token}", limit=10, window_seconds=60)
    not_found = HTTPException(status.HTTP_404_NOT_FOUND, {"code": "WEBHOOK_NOT_FOUND", "message": "Invalid webhook token"})

    row = (await db.execute(
        select(AgentWebhook, Agent, User)
        .join(Agent, Agent.id == AgentWebhook.agent_id)
        .join(User, User.id == AgentWebhook.user_id)
        .where(AgentWebhook.trigger_token == token, AgentWebhook.is_active.is_(True))
    )).one_or_none()
    # One answer for every refusal of who / what: a token reveals nothing.
    if row is None:
        raise not_found
    webhook, agent, user = row
    if not agent.is_active or not user.is_active or not await can_use_agent(db, user.id, agent):
        raise not_found

    tier = user.tier
    if agent.org_id:
        tier = (await db.execute(select(Organization.tier).where(
            Organization.id == agent.org_id, Organization.is_active.is_(True)))).scalar_one_or_none() or tier
    if tier == "free":
        raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "PLAN_REQUIRED",
                            "message": "Webhooks require a Pro or Business plan."})

    from app.api.v1.runs import _preflight_and_create_run
    run = await _preflight_and_create_run(agent.id, body.task, user, db, agent=agent, origin="webhook")

    await db.execute(update(AgentWebhook).where(AgentWebhook.id == webhook.id).values(
        last_triggered_at=datetime.now(timezone.utc), total_triggers=AgentWebhook.total_triggers + 1))
    await db.commit()

    data = RunOut.model_validate(run).model_dump()
    data["agent_name"] = agent.name
    return {"status": "success", "data": data}
