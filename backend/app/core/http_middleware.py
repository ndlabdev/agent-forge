"""Request id, metrics + request log, body size limit and security headers —
one pure ASGI middleware.

These were three `BaseHTTPMiddleware` classes. Each of those runs the rest
of the app in a new task and passes the response through memory streams;
three of them cost about 1 ms CPU on every request (docs/perf/api-cpu.md).
Here the response passes straight through: headers are added to the
`http.response.start` message, the body is never touched, so streaming
responses stay streamed.
"""

from __future__ import annotations

import logging
import time
import uuid

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import get_settings
from app.core import sentry
from app.core.logging_config import request_id_var

logger = logging.getLogger("app")

SKIP_LOG_PATHS = frozenset({"/api/health", "/docs", "/redoc", "/openapi.json", "/metrics"})

# Path parameters that are credentials (webhook trigger tokens, public widget
# keys): never written to logs or metric labels.
SECRET_PATH_PARAMS = frozenset({"token", "widget_key"})

# Max request body: 10MB (file uploads have their own per-file limit)
MAX_BODY_BYTES = 10 * 1024 * 1024

_WIDGET_EMBED_PREFIXES = ("/api/v1/widget/embed/", "/api/v1/widget/embed.js")

_sentry_scope = None  # sentry_sdk.get_current_scope when Sentry is on

_COMMON_HEADERS = (
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "strict-origin-when-cross-origin"),
    ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
)


def metric_path(scope: Scope) -> str:
    """The matched route's template (/api/v1/runs/{run_id}) as the metric
    label — bounded cardinality, and no ids, tokens or file names. Requests
    that match no route (404 probes) share one label: every distinct raw path
    would otherwise create a series kept in memory for the process's life."""
    # FastAPI ≥ 0.140 resolves included routers lazily: scope["route"] holds the
    # router-relative path, the full template is on the effective context.
    effective = (scope.get("fastapi") or {}).get("effective_route_context")
    path = getattr(effective, "path", None) or getattr(scope.get("route"), "path", None)
    return path or "unmatched"


def log_path(scope: Scope) -> str:
    """The real path for logs, with credential path parameters masked."""
    path = scope["path"]
    for name, value in (scope.get("path_params") or {}).items():
        if name in SECRET_PATH_PARAMS and value:
            path = path.replace(str(value), "***")
    return path


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"status": "error", "error": {"code": code, "message": message}})


def _body_size_rejection(headers: Headers) -> JSONResponse | None:
    """Reject requests with Content-Length exceeding the limit before reading the body."""
    content_length = headers.get("content-length")
    if not content_length:
        return None
    try:
        length = int(content_length)
    except (ValueError, OverflowError):
        return _error(400, "INVALID_CONTENT_LENGTH", "Invalid Content-Length header")
    if length > MAX_BODY_BYTES:
        return _error(413, "PAYLOAD_TOO_LARGE", f"Request body exceeds {MAX_BODY_BYTES // (1024 * 1024)}MB limit")
    return None


def _security_headers(path: str, request_headers: Headers) -> list[tuple[str, str]]:
    is_widget_embed = path.startswith(_WIDGET_EMBED_PREFIXES)
    out: list[tuple[str, str]] = []
    if is_widget_embed:
        # The embed page sets its own frame-ancestors (the widget's domains:
        # api/v1/widgets.widget_embed_page); embed.js is a script, not framed.
        # X-Frame-Options omitted intentionally — it can't list domains.
        pass
    else:
        out.append(("X-Frame-Options", "DENY"))
        out.append(("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'"))
        if path.startswith("/api/v1/widget/") and path.endswith("/config"):
            # embed.js reads the widget's public look from the customer's page.
            # The chat and its stream answer the embed page only (same origin):
            # no CORS for them, and core/widgets.from_embed_page checks Origin.
            origin = request_headers.get("origin", "")
            if origin:
                out.append(("Access-Control-Allow-Origin", origin))
                out.append(("Access-Control-Allow-Methods", "GET, OPTIONS"))
                out.append(("Access-Control-Allow-Headers", "Content-Type"))
                out.append(("Vary", "Origin"))
    out.extend(_COMMON_HEADERS)
    if get_settings().APP_ENV == "production":
        out.append(("Strict-Transport-Security", "max-age=31536000; includeSubDomains"))
    return out


class HTTPMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        global _sentry_scope
        if sentry.enabled():
            import sentry_sdk
            _sentry_scope = sentry_sdk.get_current_scope

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        from app.core.metrics import http_request_duration_seconds, http_requests_total

        headers = Headers(scope=scope)
        # Generate or propagate correlation ID (cap length to prevent abuse)
        incoming_id = headers.get("x-request-id")
        req_id = incoming_id[:64] if incoming_id and len(incoming_id) <= 128 else uuid.uuid4().hex[:12]
        token = request_id_var.set(req_id)
        path = scope["path"]
        status = 500
        started = False

        async def send_with_headers(message: Message) -> None:
            nonlocal status, started
            if message["type"] == "http.response.start":
                started = True
                status = message["status"]
                response_headers = MutableHeaders(scope=message)
                response_headers["X-Request-ID"] = req_id
                for name, value in _security_headers(path, headers):
                    response_headers[name] = value
            await send(message)

        start = time.monotonic()
        failed = False
        try:
            rejection = _body_size_rejection(headers)
            if rejection is not None:
                await rejection(scope, receive, send_with_headers)
            else:
                await self.app(scope, receive, send_with_headers)
        except Exception:
            failed = True
            logger.exception("Unhandled error in %s %s after %dms", scope["method"], log_path(scope),
                             round((time.monotonic() - start) * 1000))
            if started:
                raise  # the response is half sent: let the server close the connection
            await _error(500, "INTERNAL_ERROR", "An unexpected error occurred. Please try again later.")(
                scope, receive, send_with_headers)
        finally:
            duration = time.monotonic() - start
            # Labels after routing: the scope now names the matched route.
            label = metric_path(scope)
            if _sentry_scope is not None:
                # Name the (sampled) Sentry transaction after the route template —
                # never the raw path, which holds ids and tokens.
                _sentry_scope().set_transaction_name(f"{scope['method']} {label}", source="route")
            http_requests_total.labels(scope["method"], label, status).inc()
            http_request_duration_seconds.labels(scope["method"], label).observe(duration)
            if not failed and path not in SKIP_LOG_PATHS:
                logger.info("%s %s %d %dms", scope["method"], log_path(scope), status, round(duration * 1000))
            request_id_var.reset(token)
