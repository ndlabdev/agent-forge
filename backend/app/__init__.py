import logging
import time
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
from app.core.logging_config import setup_logging

setup_logging()
logger = logging.getLogger(__name__)

_SKIP_LOG_PATHS = {"/api/health", "/docs", "/redoc", "/openapi.json"}


class _RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        start = time.monotonic()
        response = await call_next(request)
        if request.url.path not in _SKIP_LOG_PATHS:
            duration_ms = round((time.monotonic() - start) * 1000)
            logger.info("%s %s %d %dms", request.method, request.url.path, response.status_code, duration_ms)
        return response


class _SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        settings = get_settings()
        if settings.APP_ENV == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response


@asynccontextmanager
async def _lifespan(app: FastAPI):
    # Startup: recover stale runs stuck from previous crashes
    from app.core.lifecycle import recover_stale_runs
    await recover_stale_runs()
    logger.info("AgentForge API started")

    yield

    # Shutdown: close DB pools and Redis connections
    from app.core.database import engine, read_engine
    from app.core.redis_client import close_all_redis
    await close_all_redis()
    await engine.dispose()
    await read_engine.dispose()
    logger.info("AgentForge API shutdown complete")


def create_app() -> FastAPI:
    settings = get_settings()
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
    app.add_middleware(_SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Authorization"],
        allow_credentials=True,
    )
    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={
                "status": "error",
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Request validation failed",
                    "details": [
                        {"loc": e.get("loc"), "msg": e.get("msg"), "type": e.get("type")}
                        for e in exc.errors(include_input=False, include_context=False)
                    ],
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

    app.include_router(health_router, prefix="/api")
    app.include_router(v1_router, prefix="/api/v1")
    app.include_router(admin_router, prefix="/api/v1/admin")
    return app
