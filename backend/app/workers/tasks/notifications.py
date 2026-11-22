"""Telling people: usage alerts, a run's outcome (bell, email, Web Push), and
approvals waiting for someone.
"""
import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from html import escape as html_escape

import redis.asyncio as aioredis
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.agent import Agent
from app.models.notification import Notification
from app.models.notification_setting import NotificationSetting
from app.models.run import Run, RunStatus
from app.models.usage_alert import UsageAlert
from app.models.user import User
from app.utils.email import send_email

logger = logging.getLogger(__name__)
settings = get_settings()


_ALERT_COOLDOWN = timedelta(hours=24)


async def _check_usage_alerts(
    db: AsyncSession, user: User, alert: UsageAlert | None = None
) -> None:
    """Check if user's credit balance or monthly spending triggers an alert."""
    if alert is None:
        result = await db.execute(
            select(UsageAlert).where(UsageAlert.user_id == user.id)
        )
        alert = result.scalar_one_or_none()
    if not alert:
        return

    now = datetime.now(timezone.utc)

    # Low credit alert
    if (
        alert.low_credit_enabled
        and user.credits <= alert.low_credit_threshold
        and (not alert.last_low_credit_alert_at or now - alert.last_low_credit_alert_at >= _ALERT_COOLDOWN)
    ):
        await _send_usage_notification(
            db, user, alert,
            title=f"Low credit balance: {user.credits} credits remaining",
            body=f"Your credit balance has dropped to {user.credits}. "
                 f"Your alert threshold is set to {alert.low_credit_threshold} credits.",
            event="low_credits",
        )
        alert.last_low_credit_alert_at = now

    # Monthly budget alert (warn at 80% and 100%)
    if alert.monthly_budget_enabled and alert.monthly_budget_limit > 0:
        from app.api.v1.usage_alerts import _get_monthly_spending
        monthly = await _get_monthly_spending(db, user.id)
        threshold_80 = int(alert.monthly_budget_limit * 0.8)

        if (
            monthly >= alert.monthly_budget_limit
            and (not alert.last_budget_alert_at or now - alert.last_budget_alert_at >= _ALERT_COOLDOWN)
        ):
            await _send_usage_notification(
                db, user, alert,
                title=f"Monthly budget reached: {monthly}/{alert.monthly_budget_limit} credits",
                body=f"You have spent {monthly} credits this month, reaching your "
                     f"budget limit of {alert.monthly_budget_limit}. New runs will be blocked.",
                event="budget_exceeded",
            )
            alert.last_budget_alert_at = now
        elif (
            monthly >= threshold_80
            and (not alert.last_budget_alert_at or now - alert.last_budget_alert_at >= _ALERT_COOLDOWN)
        ):
            await _send_usage_notification(
                db, user, alert,
                title=f"Monthly budget warning: {monthly}/{alert.monthly_budget_limit} credits (80%)",
                body=f"You have used {monthly} of your {alert.monthly_budget_limit} credit budget this month.",
                event="budget_warning",
            )
            alert.last_budget_alert_at = now

    await db.commit()


async def _send_usage_notification(
    db: AsyncSession, user: User, alert: UsageAlert, *, title: str, body: str, event: str
) -> None:
    """Create in-app and/or email notification for usage alerts."""
    if alert.alert_in_app:
        db.add(Notification(
            user_id=user.id,
            event=event,
            title=title,
            body=body,
        ))

    if alert.alert_email and user.email and user.email_notifications:
        try:
            html = (
                f"<h2>{html_escape(title)}</h2>"
                f"<p>{html_escape(body)}</p>"
                f"<p><a href=\"{html_escape(settings.FRONTEND_URL)}/settings/usage-alerts\">Manage alert settings</a></p>"
            )
            await send_email(user.email, title, html)
        except Exception:
            logger.debug("usage_alert_email_failed user=%s event=%s", user.id, event, exc_info=True)

    logger.info("usage_alert_sent user=%s event=%s", user.id, event)


_EVENT_MAP = {RunStatus.SUCCESS: "on_success", RunStatus.ERROR: "on_failure", RunStatus.TIMEOUT: "on_timeout"}


_TITLE_MAP = {
    RunStatus.SUCCESS: "Run completed successfully",
    RunStatus.ERROR: "Run failed",
    RunStatus.TIMEOUT: "Run timed out",
}


async def _send_run_notification(
    db: AsyncSession, run: Run, agent: Agent, user: User,
    redis_conn: aioredis.Redis | None = None,
) -> None:
    """Create in-app notification and optionally send email after a run completes."""
    try:
        event_field = _EVENT_MAP.get(run.status)
        if not event_field:
            return

        result = await db.execute(
            select(NotificationSetting).where(
                NotificationSetting.agent_id == agent.id,
                NotificationSetting.user_id == user.id,
            )
        )
        setting = result.scalar_one_or_none()

        # No settings row = the defaults: failures and time-outs, in-app only
        # (docs/AGENTS_UI_PLAN.md §9, Q7).
        from app.models.notification_setting import DEFAULTS
        if not (getattr(setting, event_field) if setting else DEFAULTS[event_field]):
            return

        title = f"{agent.name}: {_TITLE_MAP[run.status]}"
        body = run.task[:200]

        # In-app notification
        if not setting or setting.channel_in_app:
            notif = Notification(
                user_id=user.id,
                agent_id=agent.id,
                run_id=run.id,
                event=run.status,
                title=title,
                body=body,
            )
            # Reaches the bell at once (core/notify.py); a step of a
            # multi-step agent's run is listed there, not popped up.
            notif._live = {"pipeline_step": run.pipeline_step}
            db.add(notif)
            await db.commit()

            # How many are kept: the prune_notifications beat task (core/notify.py).

        # Email notification (check global toggle + per-agent setting)
        if setting and setting.channel_email and user.email and user.email_notifications:

            html = (
                f"<h2>{html_escape(title)}</h2>"
                f"<p><strong>Task:</strong> {html_escape(body)}</p>"
                f"<p><strong>Status:</strong> {html_escape(run.status)}</p>"
                f"<p><a href=\"{settings.FRONTEND_URL}/runs/{run.id}\">View run details</a></p>"
            )
            await send_email(user.email, title, html)

        # Web Push notification (per-agent opt-in; no-op unless VAPID configured
        # and the user has registered at least one browser subscription)
        if setting and setting.channel_push:
            await _send_web_push(db, user.id, title, body, run.id)

    except Exception:
        logger.exception("Failed to send notification for run %s", run.id)


async def _send_web_push(
    db: AsyncSession, user_id: str, title: str, body: str, run_id: str,
    *,
    url: str | None = None,
    tag: str | None = None,
    require_interaction: bool = False,
) -> None:
    """Deliver a Web Push message to all of a user's registered browsers.

    url: page opened when the notification is tapped (default: the run).
    tag: notifications with the same tag replace each other (default: run id).
    require_interaction: keep the notification on screen until the user acts
        (used for approvals, which block the run).

    No-op when VAPID isn't configured or the user has no subscriptions. Dead
    subscriptions (HTTP 404/410 from the push service) are pruned. Never raises
    into the caller — a push failure must not affect the run.
    """
    if not (settings.VAPID_PRIVATE_KEY and settings.VAPID_PUBLIC_KEY):
        return

    from app.models.push_subscription import PushSubscription

    subs = (await db.execute(
        select(PushSubscription).where(PushSubscription.user_id == user_id)
    )).scalars().all()
    if not subs:
        return

    # Keep the payload well under the ~4KB Web Push limit.
    payload = json.dumps({
        "title": title[:200],
        "body": body[:300],
        "run_id": run_id,
        "url": url or f"/runs/{run_id}",
        "tag": tag or run_id,
        "require_interaction": require_interaction,
    })

    from pywebpush import WebPushException, webpush

    vapid_claims = {"sub": settings.VAPID_SUBJECT}
    dead_ids: list[str] = []

    for sub in subs:
        try:
            await asyncio.to_thread(
                webpush,
                subscription_info={
                    "endpoint": sub.endpoint,
                    "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
                },
                data=payload,
                vapid_private_key=settings.VAPID_PRIVATE_KEY,
                vapid_claims=dict(vapid_claims),  # pywebpush mutates (adds exp/aud)
                timeout=10,
            )
        except WebPushException as e:
            status_code = getattr(e.response, "status_code", None)
            if status_code in (404, 410):
                dead_ids.append(sub.id)  # subscription expired/unsubscribed
            else:
                logger.warning("web_push_failed user=%s status=%s", user_id, status_code)
        except Exception:
            logger.warning("web_push_error user=%s sub=%s", user_id, sub.id, exc_info=True)

    if dead_ids:
        await db.execute(
            delete(PushSubscription).where(PushSubscription.id.in_(dead_ids))
        )
        await db.commit()


async def _notify_managers(
    db: AsyncSession, run: Run, agent: Agent, *, approval_id: str, tool_name: str,
    title: str | None = None, body: str | None = None,
) -> None:
    """A request waits for the agent's managers (docs/ORG_PLAN.md F7): each is
    told — bell and Web Push — the run's owner is not asked. Best-effort."""
    from app.core.agent_access import managers_of
    # tool_name: as people read it (core/tool_label).
    title = (title or f"Approval needed: {tool_name}")[:200]
    body = (body or f"A run of '{agent.name}' wants to use {tool_name}. Review and approve or reject.")[:500]
    try:
        told = []
        for manager_id in await managers_of(db, agent):
            if manager_id != run.user_id:
                notification = Notification(user_id=manager_id, agent_id=agent.id, run_id=run.id,
                                            event="approval_needed", title=title, body=body,
                                            link=f"/approvals/{approval_id}")
                db.add(notification)
                told.append(notification)
        await db.commit()
        for notification in told:
            await _notify_approval_needed(
                db, user_id=notification.user_id, agent_name=agent.name, run_id=run.id, approval_id=approval_id,
                tool_name=tool_name, notification_id=notification.id, title=title, body=body)
    except Exception:
        logger.warning("approval_managers_notify_failed run=%s approval=%s", run.id, approval_id, exc_info=True)


async def _notify_approval_needed(
    db: AsyncSession,
    *,
    user_id: str,
    agent_name: str,
    run_id: str,
    approval_id: str,
    tool_name: str,
    notification_id: str | None,
    title: str | None = None,
    body: str | None = None,
) -> None:
    """Real-time bell update + Web Push for a new approval request.

    The in-app Notification row is created by the caller in its own
    transaction. Push goes to every browser the user registered, regardless of
    per-agent push settings (those cover run-finished events): an approval
    blocks the run until this user acts. Best-effort — never raises.
    """
    # (title / body given: the request isn't a tool call — an approval step.)
    title = (title or f"Approval needed: {tool_name}")[:200]
    body = (body or f"Agent '{agent_name}' wants to use {tool_name}. Review and approve or reject.")[:500]
    # (The bell heard of it when its Notification was committed: core/notify.py.)
    try:
        await _send_web_push(
            db, user_id, title, body, run_id,
            url=f"/approvals/{approval_id}",
            tag=f"approval-{approval_id}",
            require_interaction=True,
        )
    except Exception:
        logger.warning("approval_push_failed run=%s", run_id, exc_info=True)
