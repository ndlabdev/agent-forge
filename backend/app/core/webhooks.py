"""Agent webhooks: whose callback a run's end goes to, and delivering it.

A webhook belongs to (agent, person). A run's callback goes to the webhook of
the person who ran it — on an organization's agent, each member gets their own
runs only — for the run sources it chose (core: everything but chat), and only
for top-level runs (not a step's or a delegated run).

Deliveries are a queue of record (`webhook_deliveries`): a run's end inserts a
pending row; `deliver` claims it, POSTs, and either finishes it or schedules a
retry (RETRY_DELAYS) on 5xx / 408 / 429 / network errors. `sweep` re-enqueues
what a lost task left and drops old deliveries. A callback that fails
MAX_FAILED_DELIVERIES deliveries in a row pauses and says so once.

Every request goes to the IP that passed the SSRF check, with SNI and
certificate verification on the real hostname (`tools/_ssrf.resolve_pinned`),
and never follows a redirect. Each one is signed over the exact bytes sent:

    X-AgentForge-Signature: t=<unix seconds>,v1=<hex HMAC-SHA256(secret, "<t>." + body)>
    X-Webhook-Signature:    <hex HMAC-SHA256(secret, body)>   (older receivers)
    X-AgentForge-Delivery:  <delivery id — the same on every retry>
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import re
import secrets
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html import escape as html_escape
from typing import Any

import httpx
from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.agent_webhook import AgentWebhook
from app.models.notification import Notification
from app.models.run import Run, RunStatus
from app.models.webhook_delivery import WebhookDelivery

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 10
RESPONSE_CHARS = 500
RESULT_CHARS = 20_000
TASK_CHARS = 2_000
ERROR_CHARS = 1_000

SOURCES = ("api", "chat", "schedule", "batch", "webhook", "widget", "mcp", "a2a")
DEFAULT_SOURCES = [s for s in SOURCES if s != "chat"]

# Waits before attempts 2…6 of one delivery.
RETRY_DELAYS = (60, 300, 1800, 7200, 21600)
MAX_ATTEMPTS = len(RETRY_DELAYS) + 1
MAX_FAILED_DELIVERIES = 20
# A delivery claimed this long ago by a worker that never finished it.
SENDING_STALE = timedelta(minutes=10)
KEEP_DELIVERIES = timedelta(days=30)

OPEN = ("pending", "retrying", "sending")


@dataclass(frozen=True)
class Sent:
    """What became of one POST."""
    status_code: int | None
    ok: bool
    error: str | None
    duration_ms: int
    response_text: str | None = None

    @property
    def retryable(self) -> bool:
        return self.status_code is None or self.status_code >= 500 or self.status_code in (408, 429)


# ── The trigger URL ──────────────────────────────────────────

# A trigger's body (JSON) and what a template makes of it.
BODY_LIMIT = 64 * 1024
TASK_LIMIT = 10_000
PAYLOAD_CHARS = 8_000
_PAYLOAD_FIELD = re.compile(r"\{\{\s*payload((?:\.[A-Za-z0-9_\-]+)*)\s*\}\}")


def token_hash(token: str) -> str:
    """How a trigger token is kept and looked up (the token itself isn't stored)."""
    return hashlib.sha256(token.encode()).hexdigest()


def new_token() -> tuple[str, str, str]:
    """(token — shown once, its hash, its last 4 characters)."""
    token = secrets.token_urlsafe(32)
    return token, token_hash(token), token[-4:]


def _as_text(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)


def render_task(template: str, payload: Any) -> str:
    """The webhook's task template with the trigger's JSON filled in:
    {{payload}} is all of it (cut at PAYLOAD_CHARS); {{payload.a.0.b}} one
    value (an object key or a list index; missing → empty). Plain replacement —
    nothing in the payload is evaluated or re-expanded."""
    def value(match: re.Match[str]) -> str:
        path = [p for p in match.group(1).split(".") if p]
        if not path:
            return _as_text(payload)[:PAYLOAD_CHARS]
        node: Any = payload
        for key in path:
            if isinstance(node, dict) and key in node:
                node = node[key]
            elif isinstance(node, list) and key.isdigit() and int(key) < len(node):
                node = node[int(key)]
            else:
                return ""
        return "" if node is None else _as_text(node)[:PAYLOAD_CHARS]
    return _PAYLOAD_FIELD.sub(value, template)[:TASK_LIMIT]


def task_for_trigger(payload: Any, template: str | None) -> str | None:
    """A trigger's task: the template filled in when the webhook has one,
    else the body's own "task". None: neither."""
    if template:
        return render_task(template, payload).strip() or None
    if isinstance(payload, dict) and isinstance(payload.get("task"), str) and payload["task"].strip():
        return payload["task"][:TASK_LIMIT]
    return None


# ── The request ──────────────────────────────────────────────


def encode(payload: dict[str, Any]) -> bytes:
    """The exact bytes that are signed and sent (stable key order, UTF-8)."""
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str).encode()


def signature(secret: str, body: bytes) -> str:
    """X-Webhook-Signature: HMAC-SHA256 of the exact body sent, hex."""
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def signed_headers(secret: str | None, body: bytes, delivery_id: str | None, now: int | None = None) -> dict[str, str]:
    headers: dict[str, str] = {}
    if delivery_id:
        headers["X-AgentForge-Delivery"] = delivery_id
    if secret:
        t = now if now is not None else int(time.time())
        v1 = hmac.new(secret.encode(), f"{t}.".encode() + body, hashlib.sha256).hexdigest()
        headers["X-AgentForge-Signature"] = f"t={t},v1={v1}"
        headers["X-Webhook-Signature"] = signature(secret, body)
    return headers


async def post(url: str, body: bytes, headers: dict[str, str]) -> Sent:
    """POST *body* to *url*, pinned to its checked IP. Never raises."""
    from app.tools._ssrf import resolve_pinned, safe_async_client
    started = time.monotonic()
    try:
        pinned_url, host, extensions = await resolve_pinned(url)
    except ValueError:
        return Sent(None, False, "The URL is blocked by the security policy", 0)
    try:
        async with safe_async_client(timeout=TIMEOUT_SECONDS) as client:
            resp = await client.post(pinned_url, content=body, extensions=extensions,
                                     headers={"Content-Type": "application/json", **headers, "Host": host})
    except httpx.TimeoutException:
        return Sent(None, False, "Timed out", int((time.monotonic() - started) * 1000))
    except httpx.HTTPError as exc:
        return Sent(None, False, f"Connection failed: {type(exc).__name__}", int((time.monotonic() - started) * 1000))
    return Sent(resp.status_code, 200 <= resp.status_code < 300, None if resp.status_code < 300 else f"HTTP {resp.status_code}",
                int((time.monotonic() - started) * 1000), (resp.text or "")[:RESPONSE_CHARS] or None)


# ── Which runs, whose webhook, what is sent ──────────────────


def run_source(run: Run, chat_message_id: str | None = None) -> str:
    """Where a run came from, as a webhook chooses its sources."""
    if run.origin in ("mcp", "a2a", "webhook", "widget"):
        return run.origin
    if chat_message_id:
        return "chat"
    if run.schedule_id:
        return "schedule"
    if run.batch_id:
        return "batch"
    return "api"


async def webhook_for_run(db: AsyncSession, run: Run) -> AgentWebhook | None:
    """The webhook a run's end goes to: its agent's, of the person who ran it —
    active, with a callback that isn't paused."""
    return (await db.execute(select(AgentWebhook).where(
        AgentWebhook.agent_id == run.agent_id, AgentWebhook.user_id == run.user_id,
        AgentWebhook.is_active.is_(True), AgentWebhook.callback_url.is_not(None),
        AgentWebhook.callback_paused_reason.is_(None),
    ))).scalar_one_or_none()


def payload_for(run: Run, agent: Agent, source: str | None) -> dict[str, Any]:
    """Version 2 of a run's callback (a superset of version 1)."""
    from app.config import get_settings
    result = run.result or ""
    payload: dict[str, Any] = {
        "version": 2,
        "event": f"run.{run.status}",
        "agent_id": agent.id,
        "agent_name": agent.name,
        "run_id": run.id,
        "run_url": f"{get_settings().FRONTEND_URL}/runs/{run.id}",
        "user_id": run.user_id,
        "source": source,
        "task": run.task[:TASK_CHARS],
        "status": run.status,
        "result": result[:RESULT_CHARS] if run.status == RunStatus.SUCCESS else None,
        "result_truncated": run.status == RunStatus.SUCCESS and len(result) > RESULT_CHARS,
        "error": (run.error_message or "")[:ERROR_CHARS] or None if run.status != RunStatus.SUCCESS else None,
        "duration_ms": run.duration_ms,
        "credits_used": run.credits_used,
        "timestamp": run.completed_at.isoformat() if run.completed_at else None,
    }
    # Structured output: the typed answer, for automations.
    if run.output is not None:
        payload["output"] = run.output
    # A multi-step agent's run: how far it got and what its steps cost.
    if run.pipeline:
        payload["steps"] = {k: run.pipeline.get(k) for k in ("current_step", "total_steps", "credits", "cost")}
    if run.batch_id:
        payload["batch_id"] = run.batch_id
    if run.schedule_id:
        payload["schedule_id"] = run.schedule_id
    return payload


def test_payload(agent_id: str) -> dict[str, Any]:
    """What a Test sends: a run's callback, with sample values."""
    from app.config import get_settings
    return {
        "version": 2, "event": "test", "agent_id": agent_id, "agent_name": None, "run_id": None,
        "run_url": f"{get_settings().FRONTEND_URL}/runs/…", "user_id": None, "source": "test",
        "task": "This is a test webhook delivery", "status": "success",
        "result": "Test successful — a run's callback carries its answer here.", "result_truncated": False,
        "error": None, "duration_ms": 0, "credits_used": 0,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


# ── Queueing and delivering ──────────────────────────────────


def _session() -> Any:
    from app.workers import tasks
    return tasks._get_session_factory()()


async def queue_for_run(db: AsyncSession, run: Run, chat_message_id: str | None = None) -> str | None:
    """A run ended: if a webhook wants it, add a pending delivery (the caller
    commits, then enqueues the returned id)."""
    if run.parent_run_id or run.status not in RunStatus.TERMINAL:
        return None
    webhook = await webhook_for_run(db, run)
    if webhook is None or run.status not in (webhook.events or []):
        return None
    source = run_source(run, chat_message_id)
    if source not in (webhook.sources or DEFAULT_SOURCES):
        return None
    delivery = WebhookDelivery(webhook_id=webhook.id, run_id=run.id, event=f"run.{run.status}",
                               url=webhook.callback_url[:2048], state="pending", attempts=0, source=source)
    db.add(delivery)
    await db.flush()
    return delivery.id


async def enqueue(delivery_id: str, countdown: int = 0) -> None:
    """Hand a delivery to a worker (best effort: the sweep picks up a miss)."""
    from app.workers import tasks
    try:
        await asyncio.to_thread(tasks.deliver_webhook_task.apply_async, args=[delivery_id], countdown=countdown)
    except Exception:
        logger.warning("webhook_enqueue_failed delivery=%s", delivery_id, exc_info=True)


async def deliver(delivery_id: str) -> str | None:
    """Make one attempt at a delivery, if it is due. Returns its state after,
    or None when there was nothing to do (not due, or another worker has it)."""
    from app.utils.crypto import decrypt_api_key_async
    async with _session() as db:
        claimed = (await db.execute(
            update(WebhookDelivery)
            .where(WebhookDelivery.id == delivery_id, WebhookDelivery.state.in_(("pending", "retrying")),
                   or_(WebhookDelivery.next_attempt_at.is_(None),
                       WebhookDelivery.next_attempt_at <= datetime.now(timezone.utc)))
            .values(state="sending").returning(WebhookDelivery.id))).scalar_one_or_none()
        await db.commit()
        if claimed is None:
            return None
        from app.models.user import User
        row = (await db.execute(
            select(WebhookDelivery, AgentWebhook, Run, Agent, User)
            .join(AgentWebhook, AgentWebhook.id == WebhookDelivery.webhook_id)
            .join(User, User.id == AgentWebhook.user_id)
            .outerjoin(Run, Run.id == WebhookDelivery.run_id)
            .outerjoin(Agent, Agent.id == AgentWebhook.agent_id)
            .where(WebhookDelivery.id == delivery_id))).one()
        delivery, webhook, run, agent, owner = row
        if run is None or agent is None or not agent.is_active or not owner.is_active \
                or not webhook.is_active or not webhook.callback_url or webhook.callback_paused_reason:
            delivery.state, delivery.success = "failed", False
            delivery.error_message = "Not sent: the callback is off, or the run, agent or account is gone"
            await db.commit()
            return "failed"
        url = webhook.callback_url
        secret = await decrypt_api_key_async(webhook.callback_secret) if webhook.callback_secret else None
        body = encode(payload_for(run, agent, delivery.source))
        db.expunge_all()  # nothing held while the request is out

    sent = await post(url, body, signed_headers(secret, body, delivery_id))

    async with _session() as db:
        delivery = await db.get(WebhookDelivery, delivery_id)
        webhook = await db.get(AgentWebhook, delivery.webhook_id)
        attempts = (delivery.attempts or 0) + 1
        values: dict[str, Any] = dict(attempts=attempts, url=url[:2048], status_code=sent.status_code,
                                      success=sent.ok, error_message=sent.error, duration_ms=sent.duration_ms,
                                      next_attempt_at=None)
        retry_in = None
        if sent.ok:
            values["state"] = "done"
            webhook.consecutive_failures = 0
            webhook.last_callback_at = datetime.now(timezone.utc)
        elif sent.retryable and attempts < MAX_ATTEMPTS:
            retry_in = RETRY_DELAYS[attempts - 1]
            values.update(state="retrying", next_attempt_at=datetime.now(timezone.utc) + timedelta(seconds=retry_in))
        else:
            values["state"] = "failed"
            webhook.consecutive_failures = (webhook.consecutive_failures or 0) + 1
            if webhook.consecutive_failures >= MAX_FAILED_DELIVERIES and not webhook.callback_paused_reason:
                _pause_callback(db, webhook, sent.error or "failed")
                await _note_callback_paused(db, webhook)
        await db.execute(update(WebhookDelivery).where(WebhookDelivery.id == delivery_id).values(**values))
        await db.commit()
    log = logger.info if sent.ok else logger.warning
    log("webhook_delivery delivery=%s attempt=%d state=%s status=%s error=%s",
        delivery_id, attempts, values["state"], sent.status_code, sent.error)
    if retry_in is not None:
        await enqueue(delivery_id, countdown=retry_in)
    return values["state"]


async def _note_callback_paused(db: AsyncSession, webhook: AgentWebhook) -> None:
    """Heedpilot paused a webhook's callback: on the Activity page of its
    agent's space, as its member's (never the endpoint or its error)."""
    from app.models.agent import Agent
    from app.utils.activity import record_activity
    agent = await db.get(Agent, webhook.agent_id)
    if agent is not None:
        await record_activity(db, org_id=agent.org_id, actor_id=webhook.user_id, event_type="webhook.callback_paused",
                              target_type="webhook", target_id=webhook.id, target_name=agent.name, agent_id=agent.id,
                              summary=f"the webhook callback of {agent.name} was paused after "
                                      f"{webhook.consecutive_failures} failed deliveries",
                              metadata={"agent": agent.name, "by": "heedpilot", "failures": webhook.consecutive_failures})


def _pause_callback(db: AsyncSession, webhook: AgentWebhook, last_error: str) -> None:
    webhook.callback_paused_reason = (
        f"Paused after {webhook.consecutive_failures} failed deliveries in a row (last: {last_error})")[:300]
    db.add(Notification(
        user_id=webhook.user_id, agent_id=webhook.agent_id, event="webhook_paused",
        title="Webhook callback paused",
        body=html_escape(f"{webhook.consecutive_failures} deliveries in a row failed (last: {last_error}). "
                         "Fix the endpoint, then save the webhook to turn the callback back on.")[:500]))
    logger.warning("webhook_callback_paused webhook=%s failures=%d", webhook.id, webhook.consecutive_failures)


async def resend(db: AsyncSession, webhook: AgentWebhook, delivery: WebhookDelivery) -> str:
    """A new delivery of the same run's end (the caller commits, then enqueues)."""
    again = WebhookDelivery(webhook_id=webhook.id, run_id=delivery.run_id, event=delivery.event,
                            url=(webhook.callback_url or delivery.url)[:2048], state="pending", attempts=0,
                            source=delivery.source)
    db.add(again)
    await db.flush()
    return again.id


async def sweep() -> int:
    """Re-enqueue deliveries a lost task left (stuck sending, or due and never
    picked up) and drop old ones. Returns how many it re-enqueued."""
    now = datetime.now(timezone.utc)
    async with _session() as db:
        await db.execute(update(WebhookDelivery).where(
            WebhookDelivery.state == "sending", WebhookDelivery.created_at < now - SENDING_STALE,
            or_(WebhookDelivery.next_attempt_at.is_(None), WebhookDelivery.next_attempt_at < now - SENDING_STALE),
        ).values(state="retrying", next_attempt_at=None))  # due at once
        due = (await db.execute(select(WebhookDelivery.id).where(
            WebhookDelivery.state.in_(("pending", "retrying")),
            or_(WebhookDelivery.next_attempt_at.is_(None), WebhookDelivery.next_attempt_at <= now - timedelta(minutes=1)),
            WebhookDelivery.created_at < now - timedelta(minutes=1),
        ).order_by(WebhookDelivery.created_at).limit(500))).scalars().all()
        old = select(WebhookDelivery.id).where(
            WebhookDelivery.created_at < now - KEEP_DELIVERIES, WebhookDelivery.state.not_in(OPEN)).limit(5000)
        await db.execute(delete(WebhookDelivery).where(WebhookDelivery.id.in_(old.scalar_subquery())))
        # Idempotency keys past their day.
        from app.models.webhook_trigger_key import WebhookTriggerKey as Key
        expired = select(Key.id).where(Key.created_at < now - timedelta(days=1)).limit(5000)
        await db.execute(delete(Key).where(Key.id.in_(expired.scalar_subquery())))
        await db.commit()
    for delivery_id in due:
        await enqueue(delivery_id)
    if due:
        logger.info("webhook_sweep requeued=%d", len(due))
    return len(due)


async def disable_for_org_exit(db: AsyncSession, org_id: str, user_id: str) -> int:
    """Someone left an organization: their webhooks on its agents stop (the
    trigger URL no longer starts runs, no callbacks). The caller commits."""
    off = (await db.execute(
        update(AgentWebhook).where(
            AgentWebhook.user_id == user_id, AgentWebhook.is_active.is_(True),
            AgentWebhook.agent_id.in_(select(Agent.id).where(Agent.org_id == org_id)),
        ).values(is_active=False).returning(AgentWebhook.id))).scalars().all()
    if off:
        logger.info("webhooks_disabled_org_exit org=%s user=%s count=%d", org_id, user_id, len(off))
    return len(off)
