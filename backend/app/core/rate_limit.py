import time

from fastapi import Depends, HTTPException, Request, status

from app.api.deps import get_current_user, get_current_user_or_api_key
from app.config import get_settings
from app.core.redis_client import get_redis
from app.models.user import User

settings = get_settings()

# Sliding window rate limit via Redis sorted set (Lua script).
# All operations are atomic within the script:
# - Remove entries older than the window
# - Add current request with timestamp as score
# - Count entries in the window
# - Get oldest entry score for retry-after calculation
# - Set TTL to auto-expire the key
# Returns {count, oldest_score} to avoid a second non-atomic call.
_SLIDING_WINDOW_SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local req_id = ARGV[3]

redis.call('ZREMRANGEBYSCORE', key, 0, now - window)
redis.call('ZADD', key, now, req_id)
local count = redis.call('ZCARD', key)
redis.call('EXPIRE', key, window)

local oldest = 0
if count > 0 then
    local first = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
    if first and #first >= 2 then
        oldest = tonumber(first[2])
    end
end

return {count, tostring(oldest)}
"""

_request_counter = 0


def _get_client_ip(request: Request) -> str:
    """Return the real client IP, honoring X-Forwarded-For only from trusted proxies.

    Walks the XFF chain right-to-left, peeling off each trusted hop. The first
    untrusted address from the right is the true client. Naively taking the
    leftmost XFF value (the OLD implementation) let any client spoof
    `X-Forwarded-For: <victim_ip>` and pin rate-limit counters on the victim
    (DoS) or rotate values to bypass per-IP register/login limits.
    See PRODUCTION_AUDIT SEC-H1.
    """
    immediate = request.client.host if request.client else "unknown"
    if immediate not in settings.TRUSTED_PROXIES:
        # Connection is not from a proxy we trust — ignore XFF entirely
        return immediate

    forwarded = request.headers.get("X-Forwarded-For")
    if not forwarded:
        return immediate

    # Peel from the right: each hop should be a trusted proxy; the first
    # non-trusted IP is the originator
    hops = [ip.strip() for ip in forwarded.split(",") if ip.strip()]
    while hops and hops[-1] in settings.TRUSTED_PROXIES:
        hops.pop()
    return hops[-1] if hops else immediate


async def check_rate_limit(key: str, limit: int, window_seconds: int) -> None:
    global _request_counter
    redis = await get_redis()
    now = time.time()
    _request_counter += 1
    request_id = f"{now}:{_request_counter}"
    result = await redis.eval(
        _SLIDING_WINDOW_SCRIPT, 1, key, now, window_seconds, request_id,
    )
    count = int(result[0])
    if count > limit:
        oldest_score = float(result[1])
        if oldest_score > 0:
            retry_after = max(1, int(window_seconds - (now - oldest_score)))
        else:
            retry_after = window_seconds
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"Retry-After": str(retry_after)},
            detail={
                "status": "error",
                "error": {
                    "code": "RATE_LIMIT_EXCEEDED",
                    "message": f"Too many requests. Try again in {retry_after} seconds.",
                },
            },
        )


async def register_rate_limit(request: Request) -> None:
    ip = _get_client_ip(request)
    await check_rate_limit(f"rl:register:{ip}", limit=3, window_seconds=3600)


async def login_rate_limit(request: Request) -> None:
    ip = _get_client_ip(request)
    await check_rate_limit(f"rl:login:{ip}", limit=5, window_seconds=900)


async def model_lifecycle_trigger_rate_limit(
    current_user: User = Depends(get_current_user_or_api_key),
) -> None:
    """Cool-down on manual model lifecycle triggers. Each manual run hits
    three provider APIs synchronously, so an admin spamming the button can
    burn rate budget / DB connections."""
    await check_rate_limit(
        f"rl:model_lifecycle:{current_user.id}",
        limit=3,
        window_seconds=300,
    )


async def run_rate_limit(
    request: Request,
    current_user: User = Depends(get_current_user_or_api_key),
) -> None:
    await check_rate_limit(f"rl:run:{current_user.id}", limit=10, window_seconds=60)
    # Also apply per-API-key rate limit if authenticated via API key
    await _check_api_key_rate_limit(request)


async def change_password_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:chpwd:{current_user.id}", limit=5, window_seconds=900)


async def checkout_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:checkout:{current_user.id}", limit=5, window_seconds=60)


async def export_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    # CSV export runs aggregation/row queries — heavier than cached analytics, so
    # cap it. Generous for a human downloading reports; blocks scripted abuse.
    await check_rate_limit(f"rl:export:{current_user.id}", limit=20, window_seconds=60)


async def resend_verification_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:resend_verify:{current_user.id}", limit=3, window_seconds=3600)


async def forgot_password_rate_limit(request: Request) -> None:
    ip = _get_client_ip(request)
    await check_rate_limit(f"rl:forgot_pwd:{ip}", limit=3, window_seconds=3600)


async def reset_password_rate_limit(request: Request) -> None:
    ip = _get_client_ip(request)
    await check_rate_limit(f"rl:reset_pwd:{ip}", limit=5, window_seconds=3600)


async def invite_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:org_invite:{current_user.id}", limit=10, window_seconds=3600)


async def accept_invitation_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:invite_accept:{current_user.id}", limit=10, window_seconds=900)


async def test_email_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:test_email:{current_user.id}", limit=3, window_seconds=3600)


async def oauth_callback_rate_limit(request: Request) -> None:
    ip = _get_client_ip(request)
    await check_rate_limit(f"rl:oauth:{ip}", limit=10, window_seconds=900)


async def set_password_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:set_pwd:{current_user.id}", limit=3, window_seconds=3600)


async def totp_verify_rate_limit(request: Request) -> None:
    ip = _get_client_ip(request)
    await check_rate_limit(f"rl:2fa:{ip}", limit=5, window_seconds=900)


async def totp_setup_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:2fa_setup:{current_user.id}", limit=5, window_seconds=3600)


async def sandbox_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:sandbox:{current_user.id}", limit=3, window_seconds=3600)


async def kb_upload_rate_limit(
    current_user: User = Depends(get_current_user_or_api_key),
) -> None:
    await check_rate_limit(f"rl:kb_upload:{current_user.id}", limit=20, window_seconds=3600)


async def api_key_create_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:api_key:{current_user.id}", limit=20, window_seconds=3600)


async def secret_create_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:secret:{current_user.id}", limit=30, window_seconds=3600)


async def prompt_create_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:prompt:{current_user.id}", limit=20, window_seconds=3600)


async def prompt_version_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:prompt_ver:{current_user.id}", limit=30, window_seconds=3600)


async def prompt_publish_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:prompt_pub:{current_user.id}", limit=10, window_seconds=3600)


async def prompt_render_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:prompt_render:{current_user.id}", limit=60, window_seconds=3600)


async def prompt_clone_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:prompt_clone:{current_user.id}", limit=10, window_seconds=60)


async def org_create_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:org_create:{current_user.id}", limit=5, window_seconds=3600)


async def webhook_test_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:webhook_test:{current_user.id}", limit=10, window_seconds=3600)


_API_KEY_TIER_LIMITS = {"free": 60, "pro": 300, "business": 600}


async def _check_api_key_rate_limit(request: Request) -> None:
    """Rate limit per platform API key — tiered by user plan."""
    api_key_id = getattr(request.state, "api_key_id", None)
    if api_key_id:
        tier = getattr(request.state, "api_key_tier", "free")
        limit = _API_KEY_TIER_LIMITS.get(tier, 60)
        await check_rate_limit(f"rl:apikey:{api_key_id}", limit=limit, window_seconds=60)


async def api_key_rate_limit(request: Request) -> None:
    """Dependency version of API key rate limiter for standalone use."""
    await _check_api_key_rate_limit(request)


async def refresh_rate_limit(request: Request) -> None:
    ip = _get_client_ip(request)
    await check_rate_limit(f"rl:refresh:{ip}", limit=10, window_seconds=900)


async def verify_email_rate_limit(request: Request) -> None:
    ip = _get_client_ip(request)
    await check_rate_limit(f"rl:verify_email:{ip}", limit=5, window_seconds=900)


async def custom_tool_create_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:custom_tool_create:{current_user.id}", limit=10, window_seconds=3600)


async def kb_create_rate_limit(
    current_user: User = Depends(get_current_user_or_api_key),
) -> None:
    await check_rate_limit(f"rl:kb_create:{current_user.id}", limit=10, window_seconds=3600)


async def stripe_portal_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:portal:{current_user.id}", limit=5, window_seconds=300)


async def webhook_regenerate_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:webhook_regen:{current_user.id}", limit=5, window_seconds=3600)


async def fine_tune_job_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:ft_job:{current_user.id}", limit=3, window_seconds=3600)


async def fine_tune_cancel_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:ft_cancel:{current_user.id}", limit=5, window_seconds=3600)


async def fine_tune_apply_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:ft_apply:{current_user.id}", limit=5, window_seconds=3600)


async def dataset_create_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:ds_create:{current_user.id}", limit=10, window_seconds=3600)


async def dataset_update_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:ds_update:{current_user.id}", limit=20, window_seconds=3600)


async def dataset_delete_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:ds_delete:{current_user.id}", limit=10, window_seconds=3600)


async def dataset_runs_add_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:ds_runs_add:{current_user.id}", limit=15, window_seconds=3600)


async def dataset_runs_remove_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:ds_runs_rm:{current_user.id}", limit=20, window_seconds=3600)


async def run_rating_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:run_rating:{current_user.id}", limit=30, window_seconds=60)


async def rated_runs_list_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:rated_runs:{current_user.id}", limit=30, window_seconds=60)


async def ab_test_create_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:ab_create:{current_user.id}", limit=5, window_seconds=3600)


async def ab_test_start_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:ab_start:{current_user.id}", limit=5, window_seconds=3600)


async def ab_test_cancel_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:ab_cancel:{current_user.id}", limit=10, window_seconds=3600)


async def ab_test_delete_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:ab_delete:{current_user.id}", limit=10, window_seconds=3600)


async def ab_test_upload_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:ab_upload:{current_user.id}", limit=30, window_seconds=3600)


async def platform_key_stats_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:pk_stats:{current_user.id}", limit=30, window_seconds=60)


async def webhook_create_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:wh_create:{current_user.id}", limit=10, window_seconds=3600)


async def webhook_delete_rate_limit(
    current_user: User = Depends(get_current_user),
) -> None:
    await check_rate_limit(f"rl:wh_delete:{current_user.id}", limit=20, window_seconds=3600)
