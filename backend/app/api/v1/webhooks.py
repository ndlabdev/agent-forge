import asyncio
import hashlib
import hmac
import json
import logging
import secrets
import time
from datetime import datetime, timezone

import httpx
import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import and_, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_owned_agent
from app.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import check_rate_limit, webhook_regenerate_rate_limit, webhook_test_rate_limit
from app.models.agent import Agent
from app.models.agent_webhook import AgentWebhook
from app.models.run import Run, RunStatus
from app.models.user import User
from app.models.user_api_key import UserApiKey
from app.models.webhook_delivery import WebhookDelivery
from app.schemas.responses import RunResponse, WebhookResponse
from app.schemas.webhook_delivery import WebhookDeliveryOut
from app.schemas.run import RunOut
from app.schemas.webhook import WebhookOut, WebhookTestRequest, WebhookTriggerRequest, WebhookUpdate
from app.tools._ssrf import check_ssrf
from app.utils.crypto import decrypt_api_key_async, encrypt_api_key
from app.workers.tasks import run_agent_task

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

    if not webhook:
        if current_user.tier == "free":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Webhooks require a Pro or Business plan.",
            )

        webhook = AgentWebhook(
            agent_id=agent_id,
            user_id=current_user.id,
            trigger_token=secrets.token_urlsafe(32),
        )
        db.add(webhook)
        await db.commit()
        await db.refresh(webhook)

    return {"status": "success", "data": _webhook_out(webhook)}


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
    if current_user.tier == "free":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This feature requires a Pro or Business plan.",
        )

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
        webhook = AgentWebhook(
            agent_id=agent_id,
            user_id=current_user.id,
            trigger_token=secrets.token_urlsafe(32),
        )
        db.add(webhook)

    updates = body.model_dump(exclude_unset=True)

    if "callback_url" in updates:
        if updates["callback_url"]:
            await check_ssrf(str(updates["callback_url"]))
        webhook.callback_url = str(updates["callback_url"]) if updates["callback_url"] else None

    if "callback_secret" in updates:
        raw_secret = updates["callback_secret"]
        if raw_secret:
            webhook.callback_secret = encrypt_api_key(raw_secret)
            webhook.callback_secret_hint = f"...{raw_secret[-4:]}"
        else:
            webhook.callback_secret = None
            webhook.callback_secret_hint = None

    if "events" in updates:
        webhook.events = updates["events"]

    if "is_active" in updates:
        webhook.is_active = updates["is_active"]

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

    payload = {
        "event": "test",
        "agent_id": agent_id,
        "run_id": None,
        "task": "This is a test webhook delivery",
        "result": "Test successful",
        "duration_ms": 0,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    headers = {"Content-Type": "application/json"}
    has_signature = False
    if webhook.callback_secret:
        secret = await decrypt_api_key_async(webhook.callback_secret)
        signature = hmac.new(
            secret.encode(), json.dumps(payload, sort_keys=True).encode(), hashlib.sha256
        ).hexdigest()
        headers["X-Webhook-Signature"] = signature
        has_signature = True

    status_code = None
    delivered = False
    error_msg = None
    duration_ms = 0
    response_body = None

    try:
        # SSRF check — prevent targeting internal services
        await check_ssrf(target_url)

        start = time.monotonic()
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(target_url, json=payload, headers=headers)
        duration_ms = int((time.monotonic() - start) * 1000)

        status_code = resp.status_code
        delivered = resp.status_code < 400
        response_body = resp.text[:500] if resp.text else None
    except ValueError:
        error_msg = "Callback URL blocked by security policy"
    except httpx.RequestError as exc:
        error_msg = f"Connection failed: {type(exc).__name__}"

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
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Rate limit: 10 triggers per minute per token
    await check_rate_limit(f"rl:webhook:{token}", limit=10, window_seconds=60)

    result = await db.execute(
        select(AgentWebhook).where(
            and_(AgentWebhook.trigger_token == token, AgentWebhook.is_active == True)  # noqa: E712
        )
    )
    webhook = result.scalar_one_or_none()
    if not webhook:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "WEBHOOK_NOT_FOUND", "message": "Invalid webhook token"},
        )

    # Verify agent still exists and is active
    agent_result = await db.execute(
        select(Agent).where(and_(Agent.id == webhook.agent_id, Agent.is_active == True))  # noqa: E712
    )
    agent = agent_result.scalar_one_or_none()
    if not agent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "AGENT_NOT_FOUND", "message": "Agent not found or inactive"},
        )

    # Verify owner is active and has credits
    user_result = await db.execute(select(User).where(User.id == webhook.user_id))
    user = user_result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "USER_INACTIVE", "message": "Agent owner account is inactive"},
        )

    # Check BYOK — skip credit check if user has active API key for model's provider
    from app.core.llm_router import get_credit_cost, select_model, get_provider
    model = select_model(user.tier, agent.model_preference, body.task)

    byok_result = await db.execute(
        select(UserApiKey.id).where(
            UserApiKey.user_id == user.id,
            UserApiKey.provider == get_provider(model),
            UserApiKey.is_active == True,  # noqa: E712
        ).limit(1)
    )
    has_byok = byok_result.scalar_one_or_none() is not None

    if not has_byok:
        credit_cost = get_credit_cost(model)
        if user.credits < credit_cost:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail={"code": "INSUFFICIENT_CREDITS", "message": f"Agent owner needs {credit_cost} credits"},
            )

    # Advisory lock to prevent TOCTOU race on concurrent run count.
    # Use Postgres' `hashtext` for a deterministic lock id — Python's `hash()`
    # is salted per-process so concurrent workers would compute different ids
    # and the lock would not actually serialize them. See SEC-H3.
    from app.core.llm_router import get_concurrent_limit
    await db.execute(sa.text("SELECT pg_advisory_xact_lock(hashtext(:user_id))"), {"user_id": webhook.user_id})

    # Check concurrent run limit
    concurrent_limit = get_concurrent_limit(user.tier)
    active_count_result = await db.execute(
        select(func.count()).select_from(Run).where(
            and_(Run.user_id == user.id, Run.status.in_(RunStatus.COUNTED))
        )
    )
    if active_count_result.scalar() >= concurrent_limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "CONCURRENT_LIMIT_EXCEEDED", "message": "Too many concurrent runs"},
        )

    run = Run(
        agent_id=webhook.agent_id,
        user_id=webhook.user_id,
        task=body.task,
        status=RunStatus.PENDING,
    )
    db.add(run)

    await db.execute(
        update(AgentWebhook)
        .where(AgentWebhook.id == webhook.id)
        .values(
            last_triggered_at=datetime.now(timezone.utc),
            total_triggers=AgentWebhook.total_triggers + 1,
        )
    )

    await db.commit()
    await db.refresh(run)

    await asyncio.to_thread(run_agent_task.delay, run.id)

    data = RunOut.model_validate(run).model_dump()
    data["agent_name"] = agent.name
    return {"status": "success", "data": data}
