import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.config import get_settings

logger = logging.getLogger(__name__)


class _SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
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

    # Shutdown: close DB pool and Redis connections
    from app.core.database import engine
    from app.core.redis_client import close_redis
    await close_redis()
    await engine.dispose()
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
    app.add_middleware(_SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Authorization"],
        allow_credentials=True,
    )
    from app.api.health import router as health_router
    from app.api.v1 import router as v1_router

    app.include_router(health_router, prefix="/api")
    app.include_router(v1_router, prefix="/api/v1")
    return app