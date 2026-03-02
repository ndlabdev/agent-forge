import asyncio
import time
from datetime import datetime, timezone

from fastapi import APIRouter
from sqlalchemy import text

from app.core.database import AsyncSessionFactory
from app.core.memory import get_chroma_client
from app.core.redis_client import get_redis
from app.schemas.responses import HealthResponse, ServiceCheck

router = APIRouter()


async def _check_postgres() -> ServiceCheck:
    try:
        start = time.monotonic()
        async with AsyncSessionFactory() as session:
            await session.execute(text("SELECT 1"))
        latency = (time.monotonic() - start) * 1000
        return ServiceCheck(status="ok", latency_ms=round(latency, 2))
    except Exception as exc:
        return ServiceCheck(status="error", error=str(exc)[:200])


async def _check_redis() -> ServiceCheck:
    try:
        start = time.monotonic()
        redis = await get_redis()
        await redis.ping()
        latency = (time.monotonic() - start) * 1000
        return ServiceCheck(status="ok", latency_ms=round(latency, 2))
    except Exception as exc:
        return ServiceCheck(status="error", error=str(exc)[:200])


async def _check_chromadb() -> ServiceCheck:
    try:
        start = time.monotonic()
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, lambda: get_chroma_client().heartbeat())
        latency = (time.monotonic() - start) * 1000
        return ServiceCheck(status="ok", latency_ms=round(latency, 2))
    except Exception as exc:
        return ServiceCheck(status="error", error=str(exc)[:200])


@router.get("/health", summary="Service health check with dependency status", response_model=HealthResponse)
async def health_check():
    postgres, redis, chromadb = await asyncio.gather(
        _check_postgres(),
        _check_redis(),
        _check_chromadb(),
    )

    checks = {
        "postgres": postgres,
        "redis": redis,
        "chromadb": chromadb,
    }

    all_ok = all(c.status == "ok" for c in checks.values())

    return {
        "status": "healthy" if all_ok else "degraded",
        "service": "agentforge-api",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
    }
