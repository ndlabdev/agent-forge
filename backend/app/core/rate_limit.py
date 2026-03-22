from fastapi import Depends, HTTPException, Request, status

from app.api.deps import get_current_user, get_current_user_or_api_key
from app.config import get_settings
from app.core.redis_client import get_redis
from app.models.user import User

settings = get_settings()

# Atomic INCR + conditional EXPIRE via Lua — prevents permanent-ban if app crashes
# between INCR and EXPIRE
_INCR_EXPIRE_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return count
"""


def _get_client_ip(request: Request) -> str:
    """Return real client IP. Only trusts X-Forwarded-For from configured proxies."""
    client_ip = request.client.host if request.client else "unknown"
    if client_ip in settings.TRUSTED_PROXIES:
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return client_ip


async def check_rate_limit(key: str, limit: int, window_seconds: int) -> None:
    redis = await get_redis()
    count = await redis.eval(_INCR_EXPIRE_SCRIPT, 1, key, window_seconds)
    if count > limit:
        ttl = await redis.ttl(key)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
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
    ip = _get_client_ip(request)
    await check_rate_limit(f"rl:register:{ip}", limit=3, window_seconds=3600)


async def login_rate_limit(request: Request) -> None:
    ip = _get_client_ip(request)
    await check_rate_limit(f"rl:login:{ip}", limit=5, window_seconds=900)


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
