import asyncio
import hmac

from redis.asyncio import Redis

from app.config import get_settings
from app.utils.security import hash_token

settings = get_settings()

_redis: Redis | None = None
_redis_lock = asyncio.Lock()


async def get_redis() -> Redis:
    global _redis
    async with _redis_lock:
        if _redis is None:
            _redis = await Redis.from_url(settings.REDIS_URL, decode_responses=True)
        else:
            try:
                await _redis.ping()
            except (ConnectionError, TimeoutError, OSError):
                _redis = await Redis.from_url(settings.REDIS_URL, decode_responses=True)
    return _redis


async def close_redis() -> None:
    global _redis
    async with _redis_lock:
        if _redis is not None:
            await _redis.aclose()
            _redis = None


async def store_refresh_token(user_id: str, token: str) -> None:
    redis = await get_redis()
    await redis.setex(f"rt:{user_id}", settings.JWT_REFRESH_TOKEN_EXPIRES, hash_token(token))


async def verify_refresh_token(user_id: str, token: str) -> bool:
    redis = await get_redis()
    stored = await redis.get(f"rt:{user_id}")
    if not stored:
        return False
    return hmac.compare_digest(stored, hash_token(token))


async def revoke_refresh_token(user_id: str) -> None:
    redis = await get_redis()
    await redis.delete(f"rt:{user_id}")


async def store_verification_token(user_id: str, token: str) -> None:
    redis = await get_redis()
    await redis.setex(f"vt:{user_id}", settings.VERIFICATION_TOKEN_EXPIRES, hash_token(token))


async def verify_verification_token(user_id: str, token: str) -> bool:
    redis = await get_redis()
    stored = await redis.get(f"vt:{user_id}")
    if not stored:
        return False
    return hmac.compare_digest(stored, hash_token(token))


async def revoke_verification_token(user_id: str) -> None:
    redis = await get_redis()
    await redis.delete(f"vt:{user_id}")


_PASSWORD_RESET_TTL = 3600  # 1 hour


async def store_password_reset_token(user_id: str, token: str) -> None:
    redis = await get_redis()
    await redis.setex(f"pr:{user_id}", _PASSWORD_RESET_TTL, hash_token(token))


async def verify_password_reset_token(user_id: str, token: str) -> bool:
    redis = await get_redis()
    stored = await redis.get(f"pr:{user_id}")
    if not stored:
        return False
    return hmac.compare_digest(stored, hash_token(token))


async def revoke_password_reset_token(user_id: str) -> None:
    redis = await get_redis()
    await redis.delete(f"pr:{user_id}")
