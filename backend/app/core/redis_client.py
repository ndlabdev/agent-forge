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
    # Fast path: return cached connection without lock or ping
    if _redis is not None:
        return _redis

    async with _redis_lock:
        # Double-check after acquiring lock
        if _redis is not None:
            return _redis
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


# ── 2FA session (temporary token between password check and TOTP verify) ──

_2FA_SESSION_TTL = 300  # 5 minutes


async def store_2fa_session(user_id: str, session_token: str) -> None:
    redis = await get_redis()
    await redis.setex(f"2fa:{user_id}", _2FA_SESSION_TTL, hash_token(session_token))


async def verify_and_revoke_2fa_session(user_id: str, session_token: str) -> bool:
    """Atomically verify and delete a 2FA session to prevent token reuse."""
    redis = await get_redis()
    key = f"2fa:{user_id}"
    # GETDEL atomically retrieves and removes the key
    stored = await redis.getdel(key)
    if not stored:
        return False
    return hmac.compare_digest(stored, hash_token(session_token))


async def revoke_2fa_session(user_id: str) -> None:
    redis = await get_redis()
    await redis.delete(f"2fa:{user_id}")
