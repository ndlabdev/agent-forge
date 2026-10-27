"""Notifications: what each kind is, where it leads, how it reaches you
(docs/NOTIFICATIONS_PLAN.md N1–N3).

- KINDS: every `event` a Notification is made with — its group (Needs you,
  Runs, Updates, Account), its label and icon, its tone. A test keeps it whole:
  every `event="…"` in the code is here.
- link_for(): where one leads — its own `link` if the place that made it set
  one (an alert's incident, an MCP server), else from its kind, agent and run.
- Live: whatever commits a Notification, the person's `user:{id}` channel hears
  of it right after the commit (an SQLAlchemy hook) — the bell and the list
  update at once, for every kind, not only runs.
- Kept: 500 a person, 90 days (the `prune_notifications` beat task).
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, event, text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

KEEP_PER_USER = 500
KEEP_DAYS = 90

GROUPS = {
    "needs": "Needs you",
    "runs": "Runs",
    "updates": "Updates",
    "account": "Account",
}


@dataclass(frozen=True)
class Kind:
    group: str
    label: str
    icon: str
    tone: str  # error | warning | success | info | neutral


def _k(group: str, label: str, icon: str, tone: str = "neutral") -> Kind:
    return Kind(group, label, icon, tone)


KINDS: dict[str, Kind] = {
    # Needs you: something waits on you, or stopped until you act.
    "approval_needed": _k("needs", "Approval", "i-lucide-shield-alert", "warning"),
    "alert_triggered": _k("needs", "Alert", "i-lucide-siren", "error"),
    "schedule_paused": _k("needs", "Schedule paused", "i-lucide-calendar-x", "warning"),
    "mcp_server_error": _k("needs", "MCP server down", "i-lucide-server-crash", "error"),
    "mcp_server_needs_sign_in": _k("needs", "MCP sign-in", "i-lucide-log-in", "warning"),
    "mcp_tools_changed": _k("needs", "MCP tools changed", "i-lucide-shield-question", "warning"),
    "webhook_paused": _k("needs", "Webhook paused", "i-lucide-webhook", "warning"),
    "webhook_disabled": _k("needs", "Webhook off", "i-lucide-webhook-off", "warning"),
    "prompt_unavailable": _k("needs", "Prompt missing", "i-lucide-file-x", "error"),
    "batch_stopped": _k("needs", "Batch stopped", "i-lucide-circle-pause", "warning"),
    "widget_limit": _k("needs", "Widget limit", "i-lucide-message-square-warning", "warning"),
    "low_credits": _k("needs", "Low credits", "i-lucide-coins", "warning"),
    "budget_warning": _k("needs", "Budget", "i-lucide-wallet", "warning"),
    "budget_exceeded": _k("needs", "Budget reached", "i-lucide-wallet", "error"),
    # Runs: how runs, and the things made of runs, went.
    "success": _k("runs", "Run done", "i-lucide-circle-check", "success"),
    "error": _k("runs", "Run failed", "i-lucide-circle-x", "error"),
    "timeout": _k("runs", "Run timed out", "i-lucide-timer-off", "warning"),
    "approval_waiting": _k("runs", "Waiting for approval", "i-lucide-hourglass"),
    "schedule_skipped": _k("runs", "Schedule skipped", "i-lucide-calendar-minus", "warning"),
    "batch_complete": _k("runs", "Batch done", "i-lucide-layers", "success"),
    "eval_complete": _k("runs", "Eval done", "i-lucide-flask-conical", "success"),
    "eval_failed": _k("runs", "Eval failed", "i-lucide-flask-conical-off", "error"),
    "optimization_ready": _k("runs", "Optimization ready", "i-lucide-sparkles", "success"),
    "optimization_failed": _k("runs", "Optimization failed", "i-lucide-sparkles", "error"),
    "alert_resolved": _k("runs", "Alert over", "i-lucide-circle-check", "success"),
    "ab_test_complete": _k("runs", "A/B test done", "i-lucide-split", "success"),
    # Updates: things your agents use changed.
    "gallery_update": _k("updates", "Gallery update", "i-lucide-arrow-up-circle", "info"),
    "gallery_review": _k("updates", "Gallery review", "i-lucide-layout-grid", "info"),
    "gallery_removed": _k("updates", "Gallery removed", "i-lucide-layout-grid", "warning"),
    "prompt_released": _k("updates", "Prompt version", "i-lucide-scroll-text", "info"),
    "prompt_detached": _k("updates", "Prompt detached", "i-lucide-unlink", "warning"),
    "kb_removed": _k("updates", "Knowledge base deleted", "i-lucide-database", "warning"),
    "custom_tool_removed": _k("updates", "Tool deleted", "i-lucide-wrench", "warning"),
    "mcp_tools_removed": _k("updates", "MCP server deleted", "i-lucide-server", "warning"),
    # Account: you, your access, your organization.
    "access_changed": _k("account", "Access", "i-lucide-key-round", "info"),
    "org_secrets_scope": _k("account", "Organization", "i-lucide-building-2", "info"),
}

UNKNOWN = Kind("updates", "Notice", "i-lucide-bell", "neutral")


def kind_of(event: str) -> Kind:
    return KINDS.get(event, UNKNOWN)


def events_in(group: str) -> list[str]:
    return [e for e, k in KINDS.items() if k.group == group]


def link_for(n: Any) -> str | None:
    """Where a notification leads: its own link, else one from its kind."""
    if getattr(n, "link", None):
        return n.link
    e, agent, run = n.event, n.agent_id, n.run_id
    tab = {
        "schedule_paused": "schedules", "schedule_skipped": "schedules",
        "batch_complete": "batch", "batch_stopped": "batch",
        "eval_complete": "evals", "eval_failed": "evals", "ab_test_complete": "evals",
        "optimization_ready": "optimize", "optimization_failed": "optimize",
        "widget_limit": "widget", "webhook_paused": "webhooks", "webhook_disabled": "webhooks",
        "kb_removed": "knowledge", "custom_tool_removed": "config", "mcp_tools_removed": "config",
        "prompt_released": "config", "prompt_detached": "config", "gallery_update": "overview",
        "access_changed": "overview",
    }.get(e)
    if e in ("success", "error", "timeout", "approval_waiting", "prompt_unavailable") and run:
        return f"/runs/{run}"
    if e == "approval_needed":
        return f"/runs/{run}" if run else "/approvals"
    if e in ("alert_triggered", "alert_resolved"):
        return "/alerts"
    if e in ("low_credits", "budget_warning", "budget_exceeded"):
        return "/alerts#credits"
    if e.startswith("mcp_server_") or e == "mcp_tools_changed":
        return "/mcp-servers"
    if e in ("gallery_review", "gallery_removed"):
        return "/gallery/mine"
    if e == "org_secrets_scope":
        return "/settings/secrets"
    if tab and agent:
        return f"/agents/{agent}#{tab}"
    if agent:
        return f"/agents/{agent}"
    if e == "access_changed":
        return "/settings/organization"
    return None


def out(n: Any, *, is_read: bool | None = None, created_at: Any = None) -> dict:
    """A notification as the API gives it: with its kind and where it leads."""
    k = kind_of(n.event)
    return {
        "id": n.id, "event": n.event, "group": k.group, "label": k.label, "icon": k.icon, "tone": k.tone,
        "title": n.title, "body": n.body, "agent_id": n.agent_id, "run_id": n.run_id,
        "link": link_for(n), "is_read": n.is_read if is_read is None else is_read,
        "created_at": n.created_at if created_at is None else created_at,
    }


# ── Live: every committed notification reaches the person's channel ──

_KEY = "notify_new"
_pending: set[asyncio.Task] = set()


@event.listens_for(Session, "after_flush")
def _collect(session: Session, _ctx: Any) -> None:
    from app.models.notification import Notification
    new = [o for o in session.new if isinstance(o, Notification) and not getattr(o, "_published", False)]
    if new:
        now = datetime.now(timezone.utc).isoformat()
        # Not read back: created_at and is_read come from the database.
        session.info.setdefault(_KEY, []).extend(
            (o.user_id, {**out(o, is_read=False, created_at=now), **getattr(o, "_live", {})}) for o in new)


@event.listens_for(Session, "after_rollback")
def _forget(session: Session) -> None:
    session.info.pop(_KEY, None)


@event.listens_for(Session, "after_commit")
def _send(session: Session) -> None:
    items = session.info.pop(_KEY, None)
    if not items:
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return  # no loop (a sync script): the bell's poll catches up
    task = loop.create_task(_publish(items))
    _pending.add(task)
    task.add_done_callback(_pending.discard)


async def _deliver(channel: str, event_name: str, data: dict) -> None:
    # The pub/sub Redis, the one the /notifications/ws socket listens on — not
    # the cache (REDIS_PUBSUB_URL may be another server).
    from app.core import run_events
    from app.core.redis_client import get_pubsub_redis
    await run_events.publish(await get_pubsub_redis(), channel, event_name, data)


async def _publish(items: list[tuple[str, dict]]) -> None:
    try:
        for user_id, data in items:
            await _deliver(f"user:{user_id}", "notification", data)
    except Exception:
        logger.warning("notification_publish_failed n=%d", len(items), exc_info=True)


async def settled() -> None:
    """Wait for the notifications committed so far to reach their channels."""
    while _pending:
        await asyncio.gather(*list(_pending), return_exceptions=True)


# ── Kept: 500 a person, 90 days ─────────────────────────────


async def prune(db: Any, now: datetime | None = None) -> int:
    """Delete notifications older than KEEP_DAYS, and each person's beyond
    their newest KEEP_PER_USER. The caller commits."""
    from app.models.notification import Notification
    now = now or datetime.now(timezone.utc)
    old = (await db.execute(delete(Notification).where(
        Notification.created_at < now - timedelta(days=KEEP_DAYS)))).rowcount or 0
    extra = (await db.execute(text("""
        DELETE FROM notifications WHERE id IN (
            SELECT id FROM (
                SELECT id, row_number() OVER (PARTITION BY user_id ORDER BY created_at DESC, id DESC) AS n
                FROM notifications
            ) ranked WHERE n > :keep
        )"""), {"keep": KEEP_PER_USER})).rowcount or 0
    return old + extra

