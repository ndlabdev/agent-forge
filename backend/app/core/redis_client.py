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

# Refresh tokens are kept per login session ("sid" claim): one per device /
# browser, so signing in elsewhere, or logging out here, leaves the others
# alone. A session rotates its refresh token on every use; the previous one
# stays valid for a few seconds (tabs of one browser share the cookie and may
# refresh at the same time). Presenting an older token is reuse: that session
# is revoked — not the user's other sessions.

_RT_GRACE_SECONDS = 30


def _rt_key(user_id: str, sid: str) -> str:
    return f"rt:{user_id}:{sid}"


def _rt_index(user_id: str) -> str:
    return f"rts:{user_id}"


async def store_refresh_token(user_id: str, token: str, sid: str, device: dict[str, str] | None = None) -> None:
    """Record *token* as the current refresh token of session *sid* (rotating it).
    *device*, for a new session: where it signed in from (`ua`, `ip`, `at`) —
    shown to the person in Settings › Security, gone when the session ends."""
    redis = await get_redis()
    key = _rt_key(user_id, sid)
    previous = await redis.hget(key, "cur")
    mapping = {"cur": hash_token(token), "rot": str(int(datetime.now(timezone.utc).timestamp()))}
    if previous:
        mapping["prev"] = previous
    if device:
        mapping.update({k: v for k, v in device.items() if k in ("ua", "ip", "at") and v})
    ttl = settings.JWT_REFRESH_TOKEN_EXPIRES
    pipe = redis.pipeline()
    pipe.hset(key, mapping=mapping)
    pipe.expire(key, ttl)
    pipe.sadd(_rt_index(user_id), sid)
    pipe.expire(_rt_index(user_id), ttl)
    await pipe.execute()


# Compare-and-rotate, idempotent within the grace period. Only the request
# still holding the current token rotates; the new token is also kept sealed
# (`next`, 30 s) so every other request presenting the token it replaced —
# other tabs refreshing at the same moment, or a reload that aborted the
# response carrying the new cookie — receives that same new token instead
# of rotating again. Rotating again would turn the other tabs' tokens into
# "reused" ones and revoke the whole session.
_ROTATE_SCRIPT = """
if redis.call('HGET', KEYS[1], 'cur') ~= ARGV[1] then return 0 end
redis.call('HSET', KEYS[1], 'cur', ARGV[2], 'prev', ARGV[1], 'rot', ARGV[3], 'next', ARGV[6])
redis.call('EXPIRE', KEYS[1], ARGV[4])
redis.call('SADD', KEYS[2], ARGV[5])
redis.call('EXPIRE', KEYS[2], ARGV[4])
return 1
"""


async def rotate_refresh_token(user_id: str, sid: str, presented: str, new_token: str) -> bool:
    """Make *new_token* current if *presented* still is (atomic). False: another
    request rotated first — *presented* is now the previous token, in grace."""
    from app.utils.crypto import seal
    redis = await get_redis()
    now = str(int(datetime.now(timezone.utc).timestamp()))
    done = await redis.eval(_ROTATE_SCRIPT, 2, _rt_key(user_id, sid), _rt_index(user_id),
                            hash_token(presented), hash_token(new_token), now,
                            str(settings.JWT_REFRESH_TOKEN_EXPIRES), sid, seal(new_token, sid))
    return int(done) == 1


async def grace_successor(user_id: str, sid: str) -> str | None:
    """The token that replaced the previous one, while in grace (else None)."""
    from app.utils.crypto import unseal
    redis = await get_redis()
    data = await redis.hgetall(_rt_key(user_id, sid))
    if not data or not data.get("next"):
        return None
    if datetime.now(timezone.utc).timestamp() - int(data.get("rot") or 0) > _RT_GRACE_SECONDS:
        return None
    token = unseal(data["next"], sid)
    if token and hmac.compare_digest(hash_token(token), data.get("cur", "")):
        return token
    return None


async def check_refresh_token(user_id: str, sid: str | None, token: str) -> str:
    """'current' | 'grace' (the previous token, just rotated) | 'reused' (an
    older token of a live session) | 'unknown' (no such session: expired,
    logged out, revoked). Tokens without a sid (issued before sessions) are
    checked against the old single key and reported 'legacy' when they match."""
    redis = await get_redis()
    digest = hash_token(token)
    if not sid:
        stored = await redis.get(f"rt:{user_id}")
        return "legacy" if stored and hmac.compare_digest(stored, digest) else "unknown"
    data = await redis.hgetall(_rt_key(user_id, sid))
    if not data:
        return "unknown"
    if hmac.compare_digest(data.get("cur", ""), digest):
        return "current"
    rotated = int(data.get("rot") or 0)
    if data.get("prev") and hmac.compare_digest(data["prev"], digest) \
            and datetime.now(timezone.utc).timestamp() - rotated <= _RT_GRACE_SECONDS:
        return "grace"
    return "reused"


async def list_sessions(user_id: str) -> list[dict[str, str]]:
    """The user's live sessions: `sid`, and `ua` / `ip` / `at` (signed in) when
    they were recorded, `rot` (last refreshed, i.e. last active within an
    access token's life). Sessions from before devices were kept have no `at`."""
    redis = await get_redis()
    sids = sorted(await redis.smembers(_rt_index(user_id)))
    if not sids:
        return []
    pipe = redis.pipeline()
    for sid in sids:
        pipe.hgetall(_rt_key(user_id, sid))
    rows = await pipe.execute()
    return [{"sid": sid, **{k: v for k, v in row.items() if k in ("ua", "ip", "at", "rot")}}
            for sid, row in zip(sids, rows) if row and row.get("cur")]


async def revoke_refresh_session(user_id: str, sid: str) -> None:
    """End one session: its refresh token, and the access tokens it issued."""
    redis = await get_redis()
    now = str(int(datetime.now(timezone.utc).timestamp()))
    pipe = redis.pipeline()
    pipe.delete(_rt_key(user_id, sid))
    pipe.srem(_rt_index(user_id), sid)
    pipe.setex(f"bl_sid:{sid}", settings.JWT_ACCESS_TOKEN_EXPIRES, now)
    await pipe.execute()


async def revoke_refresh_token(user_id: str, except_sid: str | None = None) -> None:
    """End every session of the user (password change / reset, "revoke all
    sessions", account deletion) — or all but *except_sid*."""
    redis = await get_redis()
    sids = await redis.smembers(_rt_index(user_id))
    for sid in sids:
        if sid != except_sid:
            await revoke_refresh_session(user_id, sid)
    await redis.delete(f"rt:{user_id}")  # pre-session single token


async def is_session_revoked(sid: str | None, token_iat: int) -> bool:
    if not sid:
        return False
    redis = await get_redis()
    revoked_at = await redis.get(f"bl_sid:{sid}")
    return bool(revoked_at) and token_iat <= int(revoked_at)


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
