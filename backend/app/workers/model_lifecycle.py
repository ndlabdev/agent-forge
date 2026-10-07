"""Periodic tasks that keep the ai_models catalog in sync with providers.

- ``daily_model_health_check``: deactivates rows whose model_id no longer
  appears in the provider's live model list (or is flagged
  ``deprecated_at`` in the response for providers that publish that field).
- ``weekly_model_catalog_poll``: inserts placeholder rows for newly-released
  provider IDs so an admin can review pricing and activate them.

Safety net:
- Refuses to deactivate more than ``_MAX_DEACTIVATE_RATIO`` of a provider's
  active rows in a single run (mitigates provider API regressions).
- Refuses to insert more than ``_MAX_INSERTS_PER_RUN`` placeholder rows
  per provider per run (mitigates overly-broad filters).
- Best-effort fetch: if a provider's API errors, that provider is skipped.
- Logs every significant action to ``model_lifecycle_events`` for audit.

Retry / resilience:
- Celery ``autoretry_for=(httpx.RequestError, OSError)`` with exponential
  backoff (60s → 120s → 240s). After 3 retries the task fails and the
  next cron tick picks it up.
"""

from __future__ import annotations

import logging
import uuid

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionFactory
from app.core.model_catalog import fetch_all_provider_catalogs
from app.models.ai_model import AIModel
from app.models.model_lifecycle_event import ModelLifecycleEvent
from app.workers.celery_app import celery_app
from app.workers.loop import run_async

logger = logging.getLogger(__name__)


_PROVIDERS = ("anthropic", "openai", "google")

# Refuse to deactivate more than this fraction of a provider's active models
# in a single run. A higher number triggers ``threshold_aborted`` and the
# tasks bails out for that provider rather than silently nuking the catalog.
_MAX_DEACTIVATE_RATIO = 0.5

# Refuse to insert more than this many placeholder rows per provider per run.
_MAX_INSERTS_PER_RUN = 20


async def _log_event(
    db: AsyncSession,
    *,
    event_type: str,
    severity: str = "info",
    provider: str | None = None,
    model_id: str | None = None,
    details: dict | None = None,
) -> None:
    """Persist a structured event row. Caller controls the commit."""
    db.add(ModelLifecycleEvent(
        id=str(uuid.uuid4()),
        event_type=event_type,
        provider=provider,
        model_id=model_id,
        severity=severity,
        details=details,
    ))


async def _notify_deprecation(provider: str, deactivated: list[str]) -> None:
    """Send an admin notification for newly-deprecated models.

    Uses the existing Resend setup; silent no-op if RESEND_API_KEY is unset.
    Failures must NOT propagate — notification is a best-effort signal.
    """
    if not deactivated:
        return
    try:
        import html
        from app.config import get_settings
        s = get_settings()
        if not (s.RESEND_API_KEY and s.ADMIN_NOTIFICATION_EMAIL):
            return
        # Escape every interpolated value — model_id and provider come from
        # upstream provider responses; if a provider ever returns hostile
        # text it must not land as raw HTML in an admin's inbox.
        provider_esc = html.escape(provider)
        lines = "\n".join(f"  - {html.escape(m)}" for m in deactivated)
        subject = f"[AgentForge] {provider} deprecated {len(deactivated)} model(s)"
        body = (
            f"<p>The daily model health check just deactivated the following "
            f"<b>{provider_esc}</b> model(s) because they no longer appear in the "
            f"provider's live catalog (or were flagged deprecated upstream):</p>"
            f"<pre>{lines}</pre>"
            f"<p>Existing agents referencing these IDs will fall back to the "
            f"cheapest eligible model. Review and migrate at /admin/ai-models.</p>"
        )
        async with httpx.AsyncClient(timeout=15) as client:
            await client.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {s.RESEND_API_KEY}"},
                json={
                    "from": "AgentForge <noreply@agentforge.io>",
                    "to": [s.ADMIN_NOTIFICATION_EMAIL],
                    "subject": subject,
                    "html": body,
                },
            )
    except Exception:
        logger.warning("deprecation_email_failed", exc_info=True)


async def _run_health_check() -> dict[str, int]:
    """Detect deprecations via provider catalog. Returns telemetry dict.

    Per-provider:
      1. Fetch live model_ids; skip if fetch failed.
      2. Identify DB rows that are active but missing from live set.
      3. Apply the deactivate-ratio threshold; if exceeded → abort provider.
      4. Otherwise deactivate and log events.
    """
    catalogs = await fetch_all_provider_catalogs()
    deprecated_total = 0
    notifications: list[tuple[str, list[str]]] = []

    async with AsyncSessionFactory() as db:
        await _log_event(db, event_type="run_started", details={"task": "daily_health_check"})

        # Single query for every provider's active rows — group in Python.
        # Previously this was N separate full scans, one per provider.
        all_active = (await db.execute(
            select(AIModel).where(AIModel.is_active.is_(True))
        )).scalars().all()
        by_provider: dict[str, list[AIModel]] = {}
        for row in all_active:
            by_provider.setdefault(row.provider, []).append(row)

        for provider in _PROVIDERS:
            live = catalogs.get(provider)
            if live is None:
                await _log_event(
                    db, event_type="fetch_failed", provider=provider,
                    severity="warning",
                    details={"reason": "no_key_or_api_error"},
                )
                continue

            active_rows = by_provider.get(provider, [])
            active_count = len(active_rows)
            if active_count == 0:
                continue

            to_deactivate = [row for row in active_rows if row.model_id not in live]
            ratio = len(to_deactivate) / active_count

            if ratio > _MAX_DEACTIVATE_RATIO:
                # Safety abort — the provider list probably regressed.
                await _log_event(
                    db, event_type="threshold_aborted", provider=provider,
                    severity="error",
                    details={
                        "would_deactivate": len(to_deactivate),
                        "active": active_count,
                        "ratio": round(ratio, 3),
                        "limit": _MAX_DEACTIVATE_RATIO,
                        "affected": [r.model_id for r in to_deactivate],
                    },
                )
                logger.error(
                    "model_health_threshold_abort provider=%s would_deactivate=%d/%d ratio=%.2f",
                    provider, len(to_deactivate), active_count, ratio,
                )
                continue

            deactivated_ids: list[str] = []
            for row in to_deactivate:
                row.is_active = False
                deprecated_total += 1
                deactivated_ids.append(row.model_id)
                await _log_event(
                    db, event_type="model_deprecated", provider=provider,
                    model_id=row.model_id, severity="warning",
                    details={"display_name": row.display_name},
                )
                logger.warning(
                    "model_deprecated_detected provider=%s model_id=%s display=%s",
                    provider, row.model_id, row.display_name,
                )
            if deactivated_ids:
                notifications.append((provider, deactivated_ids))

        await _log_event(
            db, event_type="run_completed",
            details={"task": "daily_health_check", "deprecated": deprecated_total},
        )
        await db.commit()

    # Cache invalidation + email outside the DB transaction.
    if deprecated_total > 0:
        from app.core.llm_router import invalidate_model_cache
        await invalidate_model_cache()
        for provider, ids in notifications:
            await _notify_deprecation(provider, ids)

    return {"deprecated": deprecated_total}


async def _run_catalog_poll() -> dict[str, int]:
    """Detect newly-released provider models. Returns telemetry dict.

    Inserts at most ``_MAX_INSERTS_PER_RUN`` placeholders per provider so a
    misbehaving filter can't flood the admin table. Placeholders are
    is_active=false + needs_pricing=true.
    """
    catalogs = await fetch_all_provider_catalogs()
    new_total = 0

    async with AsyncSessionFactory() as db:
        await _log_event(db, event_type="run_started", details={"task": "weekly_catalog_poll"})

        for provider in _PROVIDERS:
            live = catalogs.get(provider)
            if live is None:
                await _log_event(
                    db, event_type="fetch_failed", provider=provider,
                    severity="warning",
                    details={"reason": "no_key_or_api_error"},
                )
                continue

            result = await db.execute(
                select(AIModel.model_id).where(AIModel.provider == provider)
            )
            known = {row[0] for row in result.all()}
            candidates = sorted(live - known)

            if len(candidates) > _MAX_INSERTS_PER_RUN:
                await _log_event(
                    db, event_type="threshold_aborted", provider=provider,
                    severity="error",
                    details={
                        "would_insert": len(candidates),
                        "limit": _MAX_INSERTS_PER_RUN,
                        "first_20": candidates[:20],
                    },
                )
                logger.error(
                    "catalog_poll_threshold_abort provider=%s would_insert=%d",
                    provider, len(candidates),
                )
                continue

            for new_id in candidates:
                db.add(AIModel(
                    id=str(uuid.uuid4()),
                    model_id=new_id,
                    display_name=new_id,
                    provider=provider,
                    description=f"Auto-discovered from {provider} catalog. Pricing not set.",
                    input_price=0,
                    output_price=0,
                    credit_cost=0,
                    is_free_tier=False,
                    context_window=200000,
                    max_output_tokens=4096,
                    supports_tools=True,
                    supports_vision=True,
                    supports_streaming=True,
                    icon="i-lucide-circle-help",
                    color="#94a3b8",
                    is_active=False,
                    needs_pricing=True,
                    sort_order=999,
                ))
                new_total += 1
                await _log_event(
                    db, event_type="model_new_detected", provider=provider,
                    model_id=new_id, severity="info",
                )
                logger.info(
                    "model_new_detected provider=%s model_id=%s — awaiting admin pricing",
                    provider, new_id,
                )

        await _log_event(
            db, event_type="run_completed",
            details={"task": "weekly_catalog_poll", "new_models": new_total},
        )
        await db.commit()

    return {"new_models": new_total}


# ── Celery wrappers ──────────────────────────────────────────


_RETRY_KW = {
    "autoretry_for": (httpx.RequestError, OSError),
    "retry_backoff": True,
    "retry_backoff_max": 600,
    "retry_kwargs": {"max_retries": 3},
}


@celery_app.task(name="daily_model_health_check", **_RETRY_KW)
def daily_model_health_check() -> dict[str, int]:
    """Detect deprecated provider models and deactivate the corresponding rows."""
    return run_async(_run_health_check())


@celery_app.task(name="weekly_model_catalog_poll", **_RETRY_KW)
def weekly_model_catalog_poll() -> dict[str, int]:
    """Detect new provider models and insert pricing-pending placeholder rows."""
    return run_async(_run_catalog_poll())
