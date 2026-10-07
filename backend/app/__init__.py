import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.middleware.gzip import GZipMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.config import get_settings
from app.core.logging_config import request_id_var, setup_logging

setup_logging()
logger = logging.getLogger(__name__)

_SKIP_LOG_PATHS = {"/api/health", "/docs", "/redoc", "/openapi.json", "/metrics"}

# Path parameters that are credentials (webhook trigger tokens, public widget
# keys): never written to logs or metric labels.
_SECRET_PATH_PARAMS = frozenset({"token", "widget_key"})


def _metric_path(request: Request) -> str:
    """The matched route's template (/api/v1/runs/{run_id}) as the metric
    label — bounded cardinality, and no ids, tokens or file names. Requests
    that match no route (404 probes) share one label: every distinct raw path
    would otherwise create a series kept in memory for the process's life."""
    # FastAPI ≥ 0.140 resolves included routers lazily: scope["route"] holds the
    # router-relative path, the full template is on the effective context.
    effective = (request.scope.get("fastapi") or {}).get("effective_route_context")
    path = getattr(effective, "path", None) or getattr(request.scope.get("route"), "path", None)
    return path or "unmatched"


def _log_path(request: Request) -> str:
    """The real path for logs, with credential path parameters masked."""
    path = request.url.path
    for name, value in (request.scope.get("path_params") or {}).items():
        if name in _SECRET_PATH_PARAMS and value:
            path = path.replace(str(value), "***")
    return path


class _RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        from app.core.metrics import http_request_duration_seconds, http_requests_total

        # Generate or propagate correlation ID (cap length to prevent abuse)
        incoming_id = request.headers.get("X-Request-ID")
        req_id = incoming_id[:64] if incoming_id and len(incoming_id) <= 128 else uuid.uuid4().hex[:12]
        token = request_id_var.set(req_id)

        path = request.url.path

        start = time.monotonic()
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id

            duration = time.monotonic() - start
            # Labels after routing: the scope now names the matched route.
            metric_path = _metric_path(request)
            http_requests_total.labels(request.method, metric_path, response.status_code).inc()
            http_request_duration_seconds.labels(request.method, metric_path).observe(duration)

            if path not in _SKIP_LOG_PATHS:
                duration_ms = round(duration * 1000)
                logger.info("%s %s %d %dms", request.method, _log_path(request), response.status_code, duration_ms)
            return response
        except Exception:
            duration = time.monotonic() - start
            metric_path = _metric_path(request)
            http_requests_total.labels(request.method, metric_path, 500).inc()
            http_request_duration_seconds.labels(request.method, metric_path).observe(duration)
            logger.exception("Unhandled error in %s %s after %dms", request.method, _log_path(request),
                             round(duration * 1000))
            return JSONResponse(
                status_code=500,
                content={
                    "status": "error",
                    "error": {
                        "code": "INTERNAL_ERROR",
                        "message": "An unexpected error occurred. Please try again later.",
                    },
                },
            )
        finally:
            request_id_var.reset(token)


# Max request body: 10MB (file uploads have their own per-file limit)
_MAX_BODY_BYTES = 10 * 1024 * 1024


class _BodySizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject requests with Content-Length exceeding the limit before reading the body."""

    async def dispatch(self, request: Request, call_next) -> Response:
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                length = int(content_length)
            except (ValueError, OverflowError):
                return JSONResponse(
                    status_code=400,
                    content={
                        "status": "error",
                        "error": {
                            "code": "INVALID_CONTENT_LENGTH",
                            "message": "Invalid Content-Length header",
                        },
                    },
                )
            if length > _MAX_BODY_BYTES:
                return JSONResponse(
                    status_code=413,
                    content={
                        "status": "error",
                        "error": {
                            "code": "PAYLOAD_TOO_LARGE",
                            "message": f"Request body exceeds {_MAX_BODY_BYTES // (1024 * 1024)}MB limit",
                        },
                    },
                )
        return await call_next(request)


class _SecurityHeadersMiddleware(BaseHTTPMiddleware):
    _WIDGET_PREFIXES = ("/api/v1/widget/embed/", "/api/v1/widget/embed.js")

    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        path = request.url.path

        is_widget_embed = any(path.startswith(p) for p in self._WIDGET_PREFIXES)
        is_widget_api = path.startswith("/api/v1/widget/") and not is_widget_embed

        if is_widget_embed:
            # Allow iframe embedding from any origin for widget pages
            response.headers["Content-Security-Policy"] = "frame-ancestors *"
            # X-Frame-Options omitted intentionally — CSP frame-ancestors takes precedence
        else:
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"

        if is_widget_api:
            # Widget public API needs cross-origin access from embedded iframes.
            # Domain-level authorization is enforced in widget_chat via allowed_domains.
            origin = request.headers.get("origin", "")
            if origin:
                response.headers["Access-Control-Allow-Origin"] = origin
                response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
                response.headers["Access-Control-Allow-Headers"] = "Content-Type"
                response.headers["Vary"] = "Origin"

        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        settings = get_settings()
        if settings.APP_ENV == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response


@asynccontextmanager
async def _lifespan(app: FastAPI):
    # Runs execute in Celery workers, not here: an API (re)start — a deploy, a
    # dev reload, one of several uvicorn workers being replaced — must not
    # touch them. Runs whose worker really died are reclaimed (and refunded)
    # by the reap_stuck_runs beat task.
    from app.core.cache_invalidation import start_invalidation_listener, stop_invalidation_listener
    # Subscribe to cross-process cache invalidations (see CRIT-REL-3).
    # Imports below register their local-clear handlers at module load.
    import app.core.llm_router  # noqa: F401
    import app.tools.registry  # noqa: F401
    start_invalidation_listener()
    logger.info("AgentForge API started")

    yield

    # Shutdown: close DB pools and Redis connections
    from app.core.database import engine, read_engine
    from app.core.redis_client import close_all_redis
    await stop_invalidation_listener()
    await close_all_redis()
    await engine.dispose()
    if read_engine is not engine:
        await read_engine.dispose()
    logger.info("AgentForge API shutdown complete")


def create_app() -> FastAPI:
    settings = get_settings()
    # Initialize Sentry before app creation so init errors are captured too.
    # No-op when SENTRY_DSN is unset. See PRODUCTION_AUDIT REL-7.
    from app.core.sentry import init_sentry
    init_sentry("api")
    app = FastAPI(
        title="AgentForge API",
        description="AI agent platform API — create, configure, and run autonomous agents powered by Claude.",
        version="0.1.0",
        docs_url="/docs" if settings.DEBUG else None,
        redoc_url="/redoc" if settings.DEBUG else None,
        lifespan=_lifespan,
    )
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    app.add_middleware(_RequestLoggingMiddleware)
    app.add_middleware(_BodySizeLimitMiddleware)
    app.add_middleware(_SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        # X-Requested-With is required by the CSRF guard on /auth/refresh
        # (SEC-H7). Without listing it here, browsers fail the preflight and
        # silently block the actual request, logging the user out on every
        # page reload.
        allow_headers=["Content-Type", "Authorization", "X-Requested-With"],
        allow_credentials=True,
    )
    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        # exc.errors() in the installed pydantic version does not accept the
        # include_input/include_context kwargs from newer pydantic; call it
        # bare and strip the user-supplied input ourselves so we don't echo
        # secrets/PII into the response payload.
        details = [
            {"loc": e.get("loc"), "msg": e.get("msg"), "type": e.get("type")}
            for e in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "status": "error",
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Request validation failed",
                    "details": details,
                },
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "An unexpected error occurred. Please try again later.",
                },
            },
        )

    from app.api.health import router as health_router
    from app.api.v1 import router as v1_router
    from app.api.admin import router as admin_router
    from app.core.metrics import metrics_endpoint

    app.include_router(health_router, prefix="/api")
    app.include_router(v1_router, prefix="/api/v1")
    app.include_router(admin_router, prefix="/api/v1/admin")
    app.add_api_route("/metrics", metrics_endpoint, methods=["GET"], include_in_schema=False)
    return app
