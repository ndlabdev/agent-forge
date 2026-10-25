import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exception_handlers import http_exception_handler as default_http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.middleware.gzip import GZipMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import Request

from app.config import get_settings
from app.core.logging_config import setup_logging

setup_logging()
logger = logging.getLogger(__name__)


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
    logger.info("Heedpilot API started")

    yield

    # Shutdown: close DB pools and Redis connections
    from app.core.database import engine, read_engine
    from app.core.redis_client import close_all_redis
    await stop_invalidation_listener()
    await close_all_redis()
    await engine.dispose()
    if read_engine is not engine:
        await read_engine.dispose()
    logger.info("Heedpilot API shutdown complete")


def create_app() -> FastAPI:
    settings = get_settings()
    # Initialize Sentry before app creation so init errors are captured too.
    # No-op when SENTRY_DSN is unset. See PRODUCTION_AUDIT REL-7.
    from app.core.sentry import init_sentry
    init_sentry("api")
    app = FastAPI(
        title="Heedpilot API",
        description="AI agent platform API — create, configure, and run autonomous agents powered by Claude.",
        version="0.1.0",
        docs_url="/docs" if settings.DEBUG else None,
        redoc_url="/redoc" if settings.DEBUG else None,
        lifespan=_lifespan,
    )
    from app.core.http_middleware import HTTPMiddleware
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    # Request id, metrics + log, body size limit, security headers (pure ASGI).
    app.add_middleware(HTTPMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        # X-Requested-With is required by the CSRF guard on /auth/refresh
        # (SEC-H7). Without listing it here, browsers fail the preflight and
        # silently block the actual request, logging the user out on every
        # page reload.
        allow_headers=["Content-Type", "Authorization", "X-Requested-With"],
        # How long a 429 says to wait — the app's retries read it (cross-origin
        # the browser hides it otherwise).
        expose_headers=["Retry-After"],
        allow_credentials=True,
    )
    from app.core.sentry import asgi_middleware
    sentry_middleware = asgi_middleware()
    if sentry_middleware is not None:
        app.add_middleware(sentry_middleware)  # outermost: request context on every event

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        # A deliberate 5xx (provider down, feature not configured…) is still an
        # error worth seeing: log it with its traceback (→ Sentry via logging).
        if exc.status_code >= 500:
            logger.error("HTTP %d on %s %s", exc.status_code, request.method, request.url.path, exc_info=exc)
        return await default_http_exception_handler(request, exc)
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
