from fastapi import Depends, HTTPException, Request

from app.api.deps import get_current_user
from app.core.redis_client import get_redis
from app.models.user import User


async def check_rate_limit(key: str, limit: int, window_seconds: int) -> None:
    redis = await get_redis()
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, window_seconds)
    if count > limit:
        ttl = await redis.ttl(key)
        raise HTTPException(
            status_code=429,
            headers={"Retry-After": str(ttl)},
            detail={
                "status": "error",
                "error": {
                    "code": "RATE_LIMIT_EXCEEDED",
                    "message": f"Too many requests. Try again in {ttl} seconds.",
                },
            },
        )


async def register_rate_limit(request: Request) -> None:
    ip = request.client.host
    await check_rate_limit(f"rl:register:{ip}", limit=3, window_seconds=3600)


async def login_rate_limit(request: Request) -> None:
    ip = request.client.host
    await check_rate_limit(f"rl:login:{ip}", limit=5, window_seconds=900)


async def run_rate_limit(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:run:{current_user.id}", limit=10, window_seconds=60)
