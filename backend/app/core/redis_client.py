import asyncio
import hmac
from datetime import datetime, timezone

from redis.asyncio import Redis

from app.config import get_settings
from app.utils.security import hash_token

settings = get_settings()

# ── Default Redis (rate limiting, tokens, caching) ──────────────────────────

_redis: Redis | None = None
_redis_lock = asyncio.Lock()


async def get_redis() -> Redis:
    """Return the default Redis connection (REDIS_URL)."""
    global _redis
    if _redis is not None:
        return _redis

    async with _redis_lock:
        if _redis is not None:
            return _redis
        _redis = await Redis.from_url(settings.REDIS_URL, decode_responses=True)
    return _redis


# ── PubSub Redis (WebSocket pub/sub) ────────────────────────────────────────

_pubsub_redis: Redis | None = None
_pubsub_lock = asyncio.Lock()


async def get_pubsub_redis() -> Redis:
    """Return the pub/sub Redis connection (REDIS_PUBSUB_URL or REDIS_URL)."""
    global _pubsub_redis
    if _pubsub_redis is not None:
        return _pubsub_redis

    async with _pubsub_lock:
        if _pubsub_redis is not None:
            return _pubsub_redis
        url = settings.REDIS_PUBSUB_URL or settings.REDIS_URL
        _pubsub_redis = await Redis.from_url(url, decode_responses=True)
    return _pubsub_redis


# ── Lifecycle ────────────────────────────────────────────────────────────────

async def close_all_redis() -> None:
    """Close both default and pub/sub Redis connections."""
    global _redis, _pubsub_redis

    async with _redis_lock:
        if _redis is not None:
            await _redis.aclose()
            _redis = None

    async with _pubsub_lock:
        if _pubsub_redis is not None:
            await _pubsub_redis.aclose()
            _pubsub_redis = None


async def close_redis() -> None:
    """Backward-compatible alias for close_all_redis()."""
    await close_all_redis()


# ── Token helpers (all use default Redis) ────────────────────────────────────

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


# ── Access Token Blacklist (JTI-based revocation) ─────────────────────────

async def blacklist_access_token(jti: str, ttl: int = 0) -> None:
    """Add a JTI to the blacklist. TTL defaults to access token expiry."""
    redis = await get_redis()
    if ttl <= 0:
        ttl = settings.JWT_ACCESS_TOKEN_EXPIRES
    await redis.setex(f"bl:{jti}", ttl, "1")


async def is_token_blacklisted(jti: str) -> bool:
    """Check if a JTI has been revoked."""
    redis = await get_redis()
    return await redis.exists(f"bl:{jti}") == 1


async def blacklist_all_user_tokens(user_id: str) -> None:
    """Mark a user so all their tokens issued before now are invalid.

    Uses a timestamp approach: store the revocation time, and reject tokens
    issued before it.
    """
    redis = await get_redis()
    now = int(datetime.now(timezone.utc).timestamp())
    await redis.setex(f"bl_user:{user_id}", settings.JWT_ACCESS_TOKEN_EXPIRES, str(now))


async def is_user_tokens_revoked(user_id: str, token_iat: int) -> bool:
    """Check if user's tokens issued at token_iat are revoked."""
    redis = await get_redis()
    revoked_at = await redis.get(f"bl_user:{user_id}")
    if not revoked_at:
        return False
    return token_iat <= int(revoked_at)
