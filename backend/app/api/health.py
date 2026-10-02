import asyncio
import time
from datetime import datetime, timezone

from fastapi import APIRouter
from sqlalchemy import text

from app.config import get_settings
from app.core.database import AsyncSessionFactory
from app.core.redis_client import get_redis
from app.schemas.responses import HealthResponse, ServiceCheck

router = APIRouter()
settings = get_settings()


def _error_detail(exc: Exception) -> str | None:
    """Only expose error details in debug mode."""
    if settings.DEBUG:
        return str(exc)[:200]
    return None


async def _check_postgres() -> ServiceCheck:
    try:
        start = time.monotonic()
        async with AsyncSessionFactory() as session:
            await session.execute(text("SELECT 1"))
        latency = (time.monotonic() - start) * 1000
        return ServiceCheck(status="ok", latency_ms=round(latency, 2))
    except Exception as exc:
        return ServiceCheck(status="error", error=_error_detail(exc))


async def _check_redis() -> ServiceCheck:
    try:
        start = time.monotonic()
        redis = await get_redis()
        await redis.ping()
        latency = (time.monotonic() - start) * 1000
        return ServiceCheck(status="ok", latency_ms=round(latency, 2))
    except Exception as exc:
        return ServiceCheck(status="error", error=_error_detail(exc))


async def _check_vector() -> ServiceCheck:
    """RAG storage: the pgvector extension must be installed in the app DB."""
    try:
        start = time.monotonic()
        async with AsyncSessionFactory() as session:
            version = (
                await session.execute(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'"))
            ).scalar_one_or_none()
        if version is None:
            return ServiceCheck(status="error", error="pgvector extension not installed" if settings.DEBUG else None)
        latency = (time.monotonic() - start) * 1000
        return ServiceCheck(status="ok", latency_ms=round(latency, 2))
    except Exception as exc:
        return ServiceCheck(status="error", error=_error_detail(exc))


@router.get("/health", summary="Service health check with dependency status", response_model=HealthResponse)
async def health_check():
    postgres, redis, vector = await asyncio.gather(
        _check_postgres(),
        _check_redis(),
        _check_vector(),
    )

    checks = {
        "postgres": postgres,
        "redis": redis,
        "vector": vector,
    }

    all_ok = all(c.status == "ok" for c in checks.values())

    return {
        "status": "healthy" if all_ok else "degraded",
        "service": "agentforge-api",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
    }
