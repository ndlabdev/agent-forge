"""Sentry initialization for FastAPI and Celery workers.

Activated only when SENTRY_DSN is set in the environment, so local dev stays
quiet. See PRODUCTION_AUDIT REL-7.

The default `before_send` strips obvious secrets from event payloads as a
defence-in-depth — the app itself already sanitizes errors before logging,
but Sentry captures structured event data (request bodies, exception args)
that may slip through.
"""

from __future__ import annotations

import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

_SECRET_HEADER_RE = re.compile(r"(?i)(authorization|cookie|api[-_]?key|token|secret|password)")


def _scrub(event: dict, hint: dict) -> dict | None:
    """Drop or redact obvious secrets from outgoing Sentry events."""
    try:
        req = event.get("request") or {}
        headers = req.get("headers")
        if isinstance(headers, dict):
            req["headers"] = {
                k: ("[Filtered]" if _SECRET_HEADER_RE.search(k) else v)
                for k, v in headers.items()
            }
        # Drop request body — may contain user input + tokens
        if "data" in req:
            req["data"] = "[Filtered]"
        # Strip cookies entirely
        for ev_key in ("cookies",):
            if ev_key in req:
                req[ev_key] = "[Filtered]"
        event["request"] = req
    except Exception:
        # Never let scrubbing fail the event pipeline
        pass
    return event


def init_sentry(component: str) -> None:
    """Initialize Sentry for the given component ('api', 'worker', 'beat').

    Safe to call multiple times; subsequent calls are no-ops if a DSN was
    already configured.
    """
    from app.config import get_settings

    settings = get_settings()
    dsn = getattr(settings, "SENTRY_DSN", "") or ""
    if not dsn:
        return

    try:
        import sentry_sdk
        from sentry_sdk.integrations.fastapi import FastApiIntegration
        from sentry_sdk.integrations.starlette import StarletteIntegration
        from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
        from sentry_sdk.integrations.celery import CeleryIntegration
    except ImportError:
        logger.warning("sentry_init_skipped reason=sdk_not_installed")
        return

    sentry_sdk.init(
        dsn=dsn,
        environment=settings.APP_ENV,
        release=getattr(settings, "RELEASE_TAG", "") or None,
        send_default_pii=False,
        # Conservative sample rates — raise after baseline noise is understood
        traces_sample_rate=float(getattr(settings, "SENTRY_TRACES_SAMPLE_RATE", 0.05)),
        profiles_sample_rate=float(getattr(settings, "SENTRY_PROFILES_SAMPLE_RATE", 0.0)),
        integrations=[
            SqlalchemyIntegration(),
            CeleryIntegration(),
        ],
        # The Starlette / FastAPI integrations wrap every middleware and, in each
        # one, match the request against the whole router again just to name the
        # transaction — ~20 % of an API request's CPU, sampled or not
        # (docs/perf/api-cpu.md). The API gets one SentryAsgiMiddleware instead
        # (asgi_middleware below): request context on events, sampled
        # transactions named after the route template by HTTPMiddleware.
        # Errors still arrive: unhandled ones and 5xx HTTPExceptions are logged
        # with their traceback, and the logging integration sends them.
        disabled_integrations=[StarletteIntegration, FastApiIntegration],
        before_send=_scrub,
        # Tag every event with the component for cross-service filtering
        default_integrations=True,
    )
    sentry_sdk.set_tag("component", component)
    logger.info("sentry_init component=%s env=%s", component, settings.APP_ENV)


def enabled() -> bool:
    try:
        import sentry_sdk
    except ImportError:
        return False
    return sentry_sdk.get_client().is_active()


def asgi_middleware() -> type | None:
    """The outermost API middleware when Sentry is on, else None."""
    if not enabled():
        return None
    from sentry_sdk.integrations.asgi import SentryAsgiMiddleware
    return SentryAsgiMiddleware
