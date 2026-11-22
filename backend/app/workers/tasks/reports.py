"""Emails sent on a schedule: the daily / weekly digest and the reports people set up.
"""
import logging
from datetime import datetime, timedelta, timezone
from html import escape as html_escape

from sqlalchemy import case, func, select

from app.config import get_settings
from app.models.agent import Agent
from app.models.run import Run, RunStatus
from app.models.user import User
from app.utils.email import send_email
from app.workers.celery_app import celery_app
from app.workers.loop import run_async
from app.workers.tasks import infra

logger = logging.getLogger(__name__)
settings = get_settings()


def _local_now(now: datetime, tz: str | None) -> datetime:
    """*now* where the person is (their users.timezone; UTC if none or unknown)."""
    from zoneinfo import ZoneInfo
    try:
        return now.astimezone(ZoneInfo(tz)) if tz else now
    except (ValueError, LookupError):
        return now


@celery_app.task(
    name="send_email_digests",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def send_email_digests_task() -> None:
    """Send daily/weekly email digest summaries to opted-in users.

    Runs every hour via Beat. Each person gets theirs at 9:00 in their own
    time zone (users.timezone, else UTC): the daily one every day, the weekly
    one on Monday.
    """
    run_async(_send_email_digests())


async def _send_email_digests() -> None:
    from html import escape

    from app.utils.email import send_email

    # Distributed lock — prevent concurrent digest sends from multiple workers
    redis_conn = await infra._get_redis()
    lock_key = "lock:send_email_digests"
    if not await redis_conn.set(lock_key, "1", nx=True, ex=120):
        logger.debug("Skipping send_email_digests — another instance holds the lock")
        return

    now = datetime.now(timezone.utc)

    async with infra._get_session_factory()() as db:
        try:
            digest_types = ["daily", "weekly"]

            # Fetch opted-in users in keyset-paginated batches, selecting only the
            # columns the digest needs — so a large user base never loads every
            # full User row into memory at once. Row objects still expose
            # .id/.email/.email_digest by attribute, so the body is unchanged.
            _DIGEST_BATCH = 500
            last_id = ""
            while True:
                batch_result = await db.execute(
                    select(User.id, User.email, User.email_digest, User.timezone).where(
                        User.email_digest.in_(digest_types),
                        User.email_notifications.is_(True),
                        User.email.isnot(None),
                        User.is_active.is_(True),
                        User.id > last_id,
                    ).order_by(User.id.asc()).limit(_DIGEST_BATCH)
                )
                users = batch_result.all()
                if not users:
                    break
                last_id = users[-1].id

                for user in users:
                    # 9:00 where they are; the weekly one on their Monday.
                    local = _local_now(now, user.timezone)
                    if local.hour != 9 or (user.email_digest == "weekly" and local.weekday() != 0):
                        continue
                    try:
                        # Determine time window
                        if user.email_digest == "weekly":
                            since = now - timedelta(days=7)
                        else:
                            since = now - timedelta(days=1)

                        # Fetch completed runs in the window
                        runs_result = await db.execute(
                            select(Run).where(
                                Run.user_id == user.id,
                                Run.completed_at >= since,
                                Run.status.in_(RunStatus.TERMINAL),
                            ).order_by(Run.completed_at.desc()).limit(50)
                        )
                        runs = runs_result.scalars().all()

                        if not runs:
                            continue

                        # Build summary counts
                        completed = sum(1 for r in runs if r.status == RunStatus.SUCCESS)
                        failed = sum(1 for r in runs if r.status == RunStatus.ERROR)
                        timed_out = sum(1 for r in runs if r.status == RunStatus.TIMEOUT)
                        total = len(runs)

                        period = "week" if user.email_digest == "weekly" else "day"
                        subject = f"Heedpilot {period.title()}ly Digest — {total} run{'s' if total != 1 else ''}"

                        # Build HTML email
                        rows = ""
                        for r in runs[:20]:
                            status_color = {
                                RunStatus.SUCCESS: "#10b981",
                                RunStatus.ERROR: "#ef4444",
                                RunStatus.TIMEOUT: "#f59e0b",
                            }.get(r.status, "#6b7280")
                            task_preview = escape((r.task or "")[:80])
                            rows += (
                                f'<tr>'
                                f'<td style="padding:8px 12px;border-bottom:1px solid #e5e7eb">{task_preview}</td>'
                                f'<td style="padding:8px 12px;border-bottom:1px solid #e5e7eb;color:{status_color};font-weight:600">{r.status}</td>'
                                f'</tr>'
                            )

                        html = f"""
                        <div style="font-family:-apple-system,sans-serif;max-width:600px;margin:0 auto">
                          <h2 style="color:#111827">Your {period}ly digest</h2>
                          <p style="color:#6b7280">Here's a summary of your agent runs from the past {period}.</p>

                          <div style="display:flex;gap:16px;margin:20px 0">
                            <div style="background:#ecfdf5;padding:12px 16px;border-radius:8px;flex:1;text-align:center">
                              <div style="font-size:24px;font-weight:700;color:#10b981">{completed}</div>
                              <div style="font-size:12px;color:#6b7280">Completed</div>
                            </div>
                            <div style="background:#fef2f2;padding:12px 16px;border-radius:8px;flex:1;text-align:center">
                              <div style="font-size:24px;font-weight:700;color:#ef4444">{failed}</div>
                              <div style="font-size:12px;color:#6b7280">Failed</div>
                            </div>
                            <div style="background:#fffbeb;padding:12px 16px;border-radius:8px;flex:1;text-align:center">
                              <div style="font-size:24px;font-weight:700;color:#f59e0b">{timed_out}</div>
                              <div style="font-size:12px;color:#6b7280">Timed Out</div>
                            </div>
                          </div>

                          <table style="width:100%;border-collapse:collapse;font-size:14px">
                            <thead>
                              <tr style="background:#f9fafb">
                                <th style="padding:8px 12px;text-align:left;font-weight:600">Task</th>
                                <th style="padding:8px 12px;text-align:left;font-weight:600">Status</th>
                              </tr>
                            </thead>
                            <tbody>{rows}</tbody>
                          </table>

                          <p style="margin-top:24px">
                            <a href="{settings.FRONTEND_URL}/runs"
                               style="display:inline-block;padding:10px 20px;background:#6366f1;color:#fff;border-radius:8px;text-decoration:none;font-weight:500">
                              View all runs
                            </a>
                          </p>

                          <p style="margin-top:24px;font-size:12px;color:#9ca3af">
                            You're receiving this because you enabled {period}ly digests.
                            <a href="{settings.FRONTEND_URL}/settings/notifications">Manage preferences</a>
                          </p>
                        </div>
                        """

                        await send_email(user.email, subject, html)
                        logger.info("Email digest sent to user=%s type=%s runs=%d", user.id, user.email_digest, total)

                    except Exception:
                        logger.exception("Failed to send digest to user %s", user.id)

        except Exception:
            logger.exception("Failed to process email digests")


@celery_app.task(
    name="send_reports",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def send_reports_task() -> None:
    """Email scheduled analytics reports (weekly/monthly) to opted-in users."""
    run_async(_send_reports())


async def _send_reports() -> None:
    redis_conn = await infra._get_redis()
    if not await redis_conn.set("lock:send_reports", "1", nx=True, ex=120):
        logger.debug("Skipping send_reports — another instance holds the lock")
        return

    now = datetime.now(timezone.utc)

    # Hourly; each person's at 9:00 in their own time zone — weekly on their
    # Monday, monthly on their 1st. A user has a single frequency, so each is
    # emailed at most once a day.
    async with infra._get_session_factory()() as db:
        try:
            # Only the columns needed: this runs every hour over everyone opted in.
            users = (
                await db.execute(
                    select(User.id, User.email, User.timezone, User.email_report_frequency).where(
                        User.email_report_frequency.in_(["weekly", "monthly"]),
                        User.email_notifications.is_(True),
                        User.email.isnot(None),
                        User.is_active.is_(True),
                    )
                )
            ).all()
            if not users:
                return

            for user in users:
                local = _local_now(now, user.timezone)
                freq = user.email_report_frequency
                if local.hour != 9 or (local.weekday() != 0 if freq == "weekly" else local.day != 1):
                    continue
                try:
                    days = 7 if freq == "weekly" else 30
                    since = now - timedelta(days=days)

                    agg = (
                        await db.execute(
                            select(
                                func.count().label("total"),
                                func.coalesce(func.sum(case((Run.status == RunStatus.SUCCESS, 1), else_=0)), 0).label("success"),
                                func.coalesce(func.sum(Run.total_cost), 0).label("cost"),
                                func.coalesce(func.sum(Run.credits_used), 0).label("credits"),
                            ).where(Run.user_id == user.id, Run.created_at >= since)
                        )
                    ).one()
                    if not agg.total:
                        continue  # no activity → skip

                    top = (
                        await db.execute(
                            select(
                                Agent.name,
                                func.count().label("runs"),
                                func.coalesce(func.sum(Run.total_cost), 0).label("cost"),
                                func.coalesce(func.sum(Run.credits_used), 0).label("credits"),
                            )
                            .join(Agent, Run.agent_id == Agent.id)
                            .where(Run.user_id == user.id, Run.created_at >= since)
                            .group_by(Agent.id, Agent.name)
                            .order_by(func.coalesce(func.sum(Run.total_cost), 0).desc())
                            .limit(5)
                        )
                    ).all()

                    period = "Weekly" if freq == "weekly" else "Monthly"
                    success_rate = round(100 * agg.success / agg.total) if agg.total else 0
                    subject = f"Heedpilot {period} Report — {agg.total} run{'s' if agg.total != 1 else ''}, {agg.credits} credits"

                    agent_rows = "".join(
                        f'<tr>'
                        f'<td style="padding:8px 12px;border-bottom:1px solid #e5e7eb">{html_escape(t.name or "—")}</td>'
                        f'<td style="padding:8px 12px;border-bottom:1px solid #e5e7eb;text-align:right">{t.runs}</td>'
                        f'<td style="padding:8px 12px;border-bottom:1px solid #e5e7eb;text-align:right">${float(t.cost):.4f}</td>'
                        f'<td style="padding:8px 12px;border-bottom:1px solid #e5e7eb;text-align:right">{t.credits}</td>'
                        f'</tr>'
                        for t in top
                    )

                    html = f"""
                    <div style="font-family:-apple-system,sans-serif;max-width:640px;margin:0 auto">
                      <h2 style="color:#111827">Your {period.lower()} report</h2>
                      <p style="color:#6b7280">Activity from the past {days} days.</p>

                      <div style="display:flex;gap:16px;margin:20px 0">
                        <div style="background:#eef2ff;padding:12px 16px;border-radius:8px;flex:1;text-align:center">
                          <div style="font-size:24px;font-weight:700;color:#6366f1">{agg.total}</div>
                          <div style="font-size:12px;color:#6b7280">Runs</div>
                        </div>
                        <div style="background:#ecfdf5;padding:12px 16px;border-radius:8px;flex:1;text-align:center">
                          <div style="font-size:24px;font-weight:700;color:#10b981">{success_rate}%</div>
                          <div style="font-size:12px;color:#6b7280">Success</div>
                        </div>
                        <div style="background:#fffbeb;padding:12px 16px;border-radius:8px;flex:1;text-align:center">
                          <div style="font-size:24px;font-weight:700;color:#f59e0b">{agg.credits}</div>
                          <div style="font-size:12px;color:#6b7280">Credits</div>
                        </div>
                      </div>

                      <h3 style="color:#111827;font-size:15px;margin-bottom:8px">Top agents by cost</h3>
                      <table style="width:100%;border-collapse:collapse;font-size:14px">
                        <thead>
                          <tr style="background:#f9fafb">
                            <th style="padding:8px 12px;text-align:left;font-weight:600">Agent</th>
                            <th style="padding:8px 12px;text-align:right;font-weight:600">Runs</th>
                            <th style="padding:8px 12px;text-align:right;font-weight:600">Cost</th>
                            <th style="padding:8px 12px;text-align:right;font-weight:600">Credits</th>
                          </tr>
                        </thead>
                        <tbody>{agent_rows}</tbody>
                      </table>

                      <p style="margin-top:24px">
                        <a href="{settings.FRONTEND_URL}/analytics"
                           style="display:inline-block;padding:10px 20px;background:#6366f1;color:#fff;border-radius:8px;text-decoration:none;font-weight:500">
                          Open analytics
                        </a>
                      </p>
                      <p style="margin-top:24px;font-size:12px;color:#9ca3af">
                        You're receiving this because you enabled {period.lower()} reports.
                        <a href="{settings.FRONTEND_URL}/settings/notifications">Manage preferences</a>
                      </p>
                    </div>
                    """

                    await send_email(user.email, subject, html)
                    logger.info("Report sent user=%s freq=%s runs=%d", user.id, freq, agg.total)
                except Exception:
                    logger.exception("Failed to send report to user %s", user.id)
        except Exception:
            logger.exception("Failed to process scheduled reports")
