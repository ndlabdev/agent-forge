import asyncio
import hashlib
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from html import escape as html_escape
from typing import Any

import sqlalchemy as sa
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import and_, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_owned_agent
from app.core import webhooks
from app.core.agent_access import Access, can_run_unattended, manages_org_of, plan_of
from app.core.database import get_db
from app.core.rate_limit import check_rate_limit, webhook_regenerate_rate_limit, webhook_test_rate_limit
from app.models.agent import Agent
from app.models.agent_webhook import AgentWebhook
from app.models.user import User
from app.models.webhook_delivery import WebhookDelivery
from app.schemas.responses import RunResponse, WebhookResponse
from app.schemas.run import RunOut
from app.schemas.webhook import WebhookTestRequest, WebhookUpdate
from app.schemas.webhook_delivery import WebhookDeliveryOut
from app.tools import _ssrf
from app.utils.crypto import decrypt_api_key_async, encrypt_api_key

logger = logging.getLogger(__name__)

# ── Management router (authenticated, under /agents) ──────────

management_router = APIRouter()



def _webhook_out(webhook: AgentWebhook, token: str | None = None) -> dict:
    """*token*: only right after it was made — it is shown once, never stored."""
    return {
        "id": webhook.id,
        "agent_id": webhook.agent_id,
        "trigger_url": f"/api/v1/webhooks/{token}/trigger" if token else None,
        "token_hint": webhook.token_hint,
        "task_template": webhook.task_template,
        "return_result": bool(webhook.return_result),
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



async def _note(db: AsyncSession, agent: Any, hook: AgentWebhook, user_id: str, event: str, summary: str,
                **meta: Any) -> None:
    """A change to a webhook, on the Activity page of its agent's space —
    never its URL, token or secret."""
    from app.utils.activity import record_activity
    await record_activity(db, org_id=agent.org_id, actor_id=user_id, event_type=event, target_type="webhook",
                          target_id=hook.id, target_name=agent.name, agent_id=agent.id, summary=summary,
                          metadata={"agent": agent.name, **meta})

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
    await get_owned_agent(agent_id, current_user.id, db, need=Access.AUTOMATE)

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


def _require_paid(tier: str) -> None:
    if tier == "free":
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
    agent = await get_owned_agent(agent_id, current_user.id, db, need=Access.AUTOMATE)
    _require_paid(await plan_of(db, agent, current_user))
    webhook = await _own_webhook(db, agent_id, current_user.id)
    token = None
    if webhook is None:
        token, token_hash, hint = webhooks.new_token()
        webhook = AgentWebhook(agent_id=agent_id, user_id=current_user.id, trigger_token_hash=token_hash, token_hint=hint)
        db.add(webhook)
        await db.flush()
    if not webhook.is_active or token:
        await _note(db, agent, webhook, current_user.id, "webhook.enabled", f"turned on a webhook for {agent.name}")
    webhook.is_active = True
    await db.commit()
    await db.refresh(webhook)
    return {"status": "success", "data": _webhook_out(webhook, token)}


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
    agent = await get_owned_agent(agent_id, current_user.id, db, need=Access.AUTOMATE)
    _require_paid(await plan_of(db, agent, current_user))
    webhook = await _own_webhook(db, agent_id, current_user.id)
    if webhook is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "WEBHOOK_NOT_FOUND", "message": "Enable the webhook first"},
        )

    updates = body.model_dump(exclude_unset=True)
    was_active = webhook.is_active
    before = {f: getattr(webhook, f) for f in ("callback_url", "events", "sources", "return_result", "task_template")}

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

    if updates.get("return_result") is not None:
        webhook.return_result = updates["return_result"]

    if "task_template" in updates:
        webhook.task_template = (updates["task_template"] or "").strip() or None

    # Saving the webhook turns a paused callback back on, with a fresh count.
    webhook.callback_paused_reason = None
    webhook.consecutive_failures = 0

    changed = sorted(f for f, v in before.items() if getattr(webhook, f) != v)
    if "callback_secret" in updates:
        changed.append("callback_secret")
    if was_active != webhook.is_active:
        await _note(db, agent, webhook, current_user.id, "webhook.enabled" if webhook.is_active else "webhook.disabled",
                    f"turned {'on' if webhook.is_active else 'off'} the webhook of {agent.name}")
    if changed:
        await _note(db, agent, webhook, current_user.id, "webhook.updated", f"edited the webhook of {agent.name}",
                    changed=changed)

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
    agent = await get_owned_agent(agent_id, current_user.id, db, need=Access.AUTOMATE)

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

    # The old URL stops working now; the new one is shown this once.
    token, webhook.trigger_token_hash, webhook.token_hint = webhooks.new_token()
    await _note(db, agent, webhook, current_user.id, "webhook.rotated", f"made a new trigger URL for {agent.name}")
    await db.commit()
    await db.refresh(webhook)

    return {"status": "success", "data": _webhook_out(webhook, token)}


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
    await get_owned_agent(agent_id, current_user.id, db, need=Access.AUTOMATE)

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

    await get_owned_agent(agent_id, current_user.id, db, need=Access.AUTOMATE)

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
    await get_owned_agent(agent_id, current_user.id, db, need=Access.AUTOMATE)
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


# ── An organization's owner and members' webhooks ───────────


@management_router.get(
    "/{agent_id}/webhooks/members",
    summary="Members' webhooks on an organization's agent (its owner only)",
)
async def list_member_webhooks(
    agent_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """What each member's webhook on this agent does — for the organization's
    owner, who can turn one off. Others get an empty list (can_manage false).
    The callback is shown by its host only: a URL may carry a secret."""
    from urllib.parse import urlparse
    agent = await get_owned_agent(agent_id, current_user.id, db, need=Access.AUTOMATE)
    if not await manages_org_of(db, agent, current_user.id):
        return {"status": "success", "data": [], "meta": {"can_manage": False}}
    rows = (await db.execute(
        select(AgentWebhook, User.name, User.email).join(User, User.id == AgentWebhook.user_id)
        .where(AgentWebhook.agent_id == agent_id, AgentWebhook.user_id != current_user.id)
        .order_by(AgentWebhook.created_at))).all()
    return {"status": "success", "meta": {"can_manage": True}, "data": [{
        "id": hook.id, "user_id": hook.user_id, "owner_name": name or email,
        "is_active": hook.is_active,
        "callback_host": urlparse(hook.callback_url).hostname if hook.callback_url else None,
        "total_triggers": hook.total_triggers or 0, "last_triggered_at": hook.last_triggered_at,
        "last_callback_at": hook.last_callback_at,
    } for hook, name, email in rows]}


@management_router.post(
    "/{agent_id}/webhooks/{webhook_id}/disable",
    summary="Turn a member's webhook off (the organization's owner)",
)
async def disable_member_webhook(
    agent_id: str,
    webhook_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _rl: None = Depends(webhook_test_rate_limit),
) -> dict:
    """Its trigger URL stops starting runs and no callbacks go out; its member
    is told. Only they can turn it back on (it runs as them)."""
    from app.models.notification import Notification
    agent = await get_owned_agent(agent_id, current_user.id, db)
    hook = None
    if await manages_org_of(db, agent, current_user.id):
        hook = (await db.execute(select(AgentWebhook).where(
            AgentWebhook.id == webhook_id, AgentWebhook.agent_id == agent_id))).scalar_one_or_none()
    if hook is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "WEBHOOK_NOT_FOUND", "message": "Webhook not found"})
    if hook.is_active:
        hook.is_active = False
        if hook.user_id != current_user.id:
            db.add(Notification(
                user_id=hook.user_id, agent_id=agent_id, event="webhook_disabled",
                title="Your webhook was turned off",
                body=html_escape(f"The owner of the organization turned off your webhook on {agent.name}: "
                                 "its trigger URL starts nothing and no callbacks are sent.")[:500]))
        logger.info("webhook_disabled_by_org_owner webhook=%s by=%s", hook.id, current_user.id)
        await _note(db, agent, hook, current_user.id, "webhook.disabled",
                    f"turned off a member's webhook on {agent.name}", member=hook.user_id)
        await db.commit()
    return {"status": "success", "data": {"id": hook.id, "is_active": False}}


# ── Trigger router (no auth — token-based, under /webhooks) ──

trigger_router = APIRouter()


IDEMPOTENCY_SECONDS = 24 * 3600
# While the run is being made (seconds): a request that died half-way frees its key soon.
IDEMPOTENCY_PENDING_SECONDS = 120
WAIT_POLL_SECONDS = 1.0


@trigger_router.post(
    "/{token}/trigger",
    status_code=status.HTTP_201_CREATED,
    summary="Trigger an agent run via webhook token",
    response_model=RunResponse,
)
async def trigger_run(
    token: str,
    request: Request,
    wait: int = Query(default=0, ge=0, le=30, description="Wait up to this many seconds for the result"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=200),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Start a run of the webhook's agent, as the person whose webhook it is —
    with every check a run of theirs has (plan, credits of the right pool,
    runs at once), and only while they may still use the agent.

    The body is any JSON: its "task", or the webhook's task template filled
    with it. The same Idempotency-Key within 24 hours returns the same run.
    With ?wait=N the answer comes back if the run ends within N seconds."""
    token_hash = webhooks.token_hash(token)
    await check_rate_limit(f"rl:webhook:{token_hash[:24]}", limit=10, window_seconds=60)
    not_found = HTTPException(status.HTTP_404_NOT_FOUND, {"code": "WEBHOOK_NOT_FOUND", "message": "Invalid webhook token"})

    row = (await db.execute(
        select(AgentWebhook, Agent, User)
        .join(Agent, Agent.id == AgentWebhook.agent_id)
        .join(User, User.id == AgentWebhook.user_id)
        .where(AgentWebhook.trigger_token_hash == token_hash, AgentWebhook.is_active.is_(True))
    )).one_or_none()
    # One answer for every refusal of who / what: a token reveals nothing.
    if row is None:
        raise not_found
    webhook, agent, user = row
    if not agent.is_active or not user.is_active or not await can_run_unattended(db, user.id, agent):
        raise not_found

    _require_paid(await plan_of(db, agent, user))

    # The caller gets answers back only when the webhook's owner allows it.
    if wait and not webhook.return_result:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "ANSWERS_NOT_RETURNED",
            "message": "This webhook doesn't return answers to its caller (its owner can turn that on)"})

    task = webhooks.task_for_trigger(await _json_body(request), webhook.task_template)
    if task is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, {
            "code": "NO_TASK",
            "message": 'Send {"task": "…"}, or give the webhook a task template to fill with what you send'})

    idem = await _claim_idempotency(db, webhook.id, idempotency_key)
    if idem and idem.get("run_id"):
        return await _respond(db, idem["run_id"], agent.name, wait, webhook.return_result, replayed=True)
    try:
        from app.api.v1.runs import _preflight_and_create_run
        run = await _preflight_and_create_run(agent.id, task, user, db, agent=agent, origin="webhook")
    except BaseException:
        await _release_idempotency(db, idem)
        raise
    await _settle_idempotency(db, idem, run.id)

    await db.execute(update(AgentWebhook).where(AgentWebhook.id == webhook.id).values(
        last_triggered_at=datetime.now(timezone.utc), total_triggers=AgentWebhook.total_triggers + 1))
    await db.commit()
    return await _respond(db, run.id, agent.name, wait, webhook.return_result)


async def _json_body(request: Request) -> Any:
    """The trigger's body as JSON (at most BODY_LIMIT bytes)."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > webhooks.BODY_LIMIT:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, {"code": "BODY_TOO_LARGE",
                            "message": f"The body may be at most {webhooks.BODY_LIMIT // 1024} KB"})
    raw = b""
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > webhooks.BODY_LIMIT:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, {"code": "BODY_TOO_LARGE",
                                "message": f"The body may be at most {webhooks.BODY_LIMIT // 1024} KB"})
    try:
        return json.loads(raw or b"{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {"code": "INVALID_JSON",
                            "message": "The body must be JSON"}) from None


# Idempotency (webhook_trigger_keys): a row per (webhook, key) — without a run
# while the run is being made, then with it.

async def _claim_idempotency(db: AsyncSession, webhook_id: str, key: str | None) -> dict | None:
    """None: no key given. {"id", "run_id"?}: replay that run, or this request
    owns the key (and makes the run). 409 while another request is making it."""
    if not key:
        return None
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from app.models.webhook_trigger_key import WebhookTriggerKey as Key
    key_hash = hashlib.sha256(key.encode()).hexdigest()
    claimed = (await db.execute(
        pg_insert(Key).values(id=str(uuid.uuid4()), webhook_id=webhook_id, key_hash=key_hash)
        .on_conflict_do_nothing(index_elements=[Key.webhook_id, Key.key_hash]).returning(Key.id)
    )).scalar_one_or_none()
    if claimed:
        await db.commit()
        return {"id": claimed}
    row = (await db.execute(select(Key).where(Key.webhook_id == webhook_id, Key.key_hash == key_hash)
                            .execution_options(populate_existing=True))).scalar_one()
    now = datetime.now(timezone.utc)
    # Past its day, or a request that died while making the run: this one takes it over.
    stale = (Key.created_at < now - timedelta(seconds=IDEMPOTENCY_SECONDS)) | (
        Key.run_id.is_(None) & (Key.created_at < now - timedelta(seconds=IDEMPOTENCY_PENDING_SECONDS)))
    taken = (await db.execute(update(Key).where(Key.id == row.id, stale)
                              .values(created_at=func.now(), run_id=None).returning(Key.id))).scalar_one_or_none()
    await db.commit()
    if taken:
        return {"id": taken}
    if row.run_id:
        return {"id": row.id, "run_id": row.run_id}
    raise HTTPException(status.HTTP_409_CONFLICT, {"code": "IN_PROGRESS",
                        "message": "A request with this Idempotency-Key is still being handled"})


async def _settle_idempotency(db: AsyncSession, idem: dict | None, run_id: str) -> None:
    """The run exists: the key now returns it (committed with the trigger)."""
    if idem:
        from app.models.webhook_trigger_key import WebhookTriggerKey as Key
        await db.execute(update(Key).where(Key.id == idem["id"]).values(run_id=run_id))


async def _release_idempotency(db: AsyncSession, idem: dict | None) -> None:
    """The run wasn't made (refused, or failed): the key may be used again."""
    if idem:
        from app.models.webhook_trigger_key import WebhookTriggerKey as Key
        try:
            await db.rollback()
            await db.execute(delete(Key).where(Key.id == idem["id"], Key.run_id.is_(None)))
            await db.commit()
        except Exception:
            logger.warning("webhook_idempotency_release_failed", exc_info=True)


# What any caller of a trigger URL learns about the run it started.
_STARTED_FIELDS = ("id", "agent_id", "status", "created_at")


async def _respond(db: AsyncSession, run_id: str, agent_name: str, wait: int, with_answer: bool, *,
                   replayed: bool = False) -> Any:
    """The run — after waiting up to *wait* seconds for it to end. 201 for a new
    run, 200 for a replay or a finished wait, 202 when still running. Its
    answer, steps and sources only when the webhook returns answers."""
    from fastapi.responses import JSONResponse
    from fastapi.encoders import jsonable_encoder
    from app.models.run import Run, RunStatus
    deadline = asyncio.get_running_loop().time() + wait
    while True:
        # Read afresh each time (the session would otherwise hand back its stale copy).
        run = (await db.execute(select(Run).where(Run.id == run_id)
                                .execution_options(populate_existing=True))).scalar_one()
        await db.commit()  # the connection goes back to the pool between looks
        if run.status in RunStatus.TERMINAL or asyncio.get_running_loop().time() >= deadline:
            break
        await asyncio.sleep(WAIT_POLL_SECONDS)
    data = RunOut.model_validate(run).model_dump()
    if not with_answer:
        data = {k: data[k] for k in _STARTED_FIELDS}
    data["agent_name"] = agent_name
    data["replayed"] = replayed
    code = status.HTTP_201_CREATED
    if wait:
        code = status.HTTP_200_OK if run.status in RunStatus.TERMINAL else status.HTTP_202_ACCEPTED
    elif replayed:
        code = status.HTTP_200_OK
    return JSONResponse(status_code=code, content=jsonable_encoder({"status": "success", "data": data}))
