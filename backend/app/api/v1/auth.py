import asyncio
import logging
import secrets
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Cookie, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.v1._auth_helpers import issue_2fa_challenge, issue_tokens, refresh_tokens, session_of
from app.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import (
    forgot_password_rate_limit,
    login_rate_limit,
    oauth_callback_rate_limit,
    refresh_bad_token_rate_limit,
    refresh_rate_limit,
    refresh_session_rate_limit,
    register_rate_limit,
    resend_verification_rate_limit,
    reset_password_rate_limit,
    set_password_rate_limit,
    verify_email_rate_limit,
)
from app.core.redis_client import (
    blacklist_all_user_tokens,
    get_redis,
    revoke_password_reset_token,
    revoke_refresh_token,
    revoke_verification_token,
    store_password_reset_token,
    store_verification_token,
    verify_password_reset_token,
    check_refresh_token,
    revoke_refresh_session,
    verify_verification_token,
)
from app.models.oauth_account import OAuthAccount
from app.models.user import User
from app.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SetPasswordRequest,
    VerifyEmailRequest,
)
from app.schemas.responses import MessageResponse, SuccessResponse, TokenResponse
from app.utils.email import send_email
from app.utils.security import (
    create_password_reset_token,
    create_verification_token,
    decode_token,
    hash_password,
    verify_password,
)

logger = logging.getLogger(__name__)
router = APIRouter()
settings = get_settings()


async def _send_verification_email(user: User) -> None:
    token = create_verification_token(user.id, user.email)
    await store_verification_token(user.id, token)
    verify_url = f"{settings.FRONTEND_URL}/verify-email?token={token}"
    await send_email(
        to=user.email,
        subject="Verify your email — Heedpilot",
        html=(
            f"<h2>Welcome to Heedpilot!</h2>"
            f"<p>Click the link below to verify your email address:</p>"
            f'<p><a href="{verify_url}">Verify Email</a></p>'
            f"<p>This link expires in 24 hours.</p>"
            f"<p>If you didn't create an account, you can safely ignore this email.</p>"
        ),
    )



@router.post("/register", status_code=status.HTTP_201_CREATED, summary="Register a new account", response_model=TokenResponse)
async def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(register_rate_limit),
) -> dict:
    result = await db.execute(select(User).where(User.email == body.email))
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "EMAIL_EXISTS", "message": "Email already registered"},
        )

    user = User(
        email=body.email,
        password_hash=hash_password(body.password),
        name=body.name,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    from app.utils.audit import record_audit
    await record_audit(db, user.id, "register", request)
    await db.commit()

    await _send_verification_email(user)
    logger.info("user_registered user=%s", user.id)

    return await issue_tokens(user, response, request)


@router.post("/login", summary="Log in with email and password")
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Rate limit counts only failed attempts. Successful logins don't burn a
    # slot, so a user can log in/out repeatedly without getting locked out;
    # brute-force protection still kicks in at 5 wrong attempts per 15 min.
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()

    if not user or not user.password_hash or not verify_password(body.password, user.password_hash):
        # Rate-limit FIRST (per-IP, raises 429 once exceeded) so a spammer who
        # knows a valid email can't amplify audit-log writes past the limit.
        await login_rate_limit(request)
        # Record on the account owner's own security log (existing account, wrong
        # password). Skipped for unknown emails — no user to attribute it to, and
        # it avoids turning the audit log into an enumeration oracle.
        if user:
            from app.utils.audit import record_audit
            await record_audit(db, user.id, "login_failed", request)
            await db.commit()
        from app.core.rate_limit import client_ip
        logger.warning("login_failed ip=%s", client_ip(request) or "unknown")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS", "message": "Invalid email or password"},
        )

    if not user.is_active:
        logger.warning("login_disabled user=%s", user.id)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ACCOUNT_DISABLED", "message": "Account has been disabled"},
        )

    # If 2FA is enabled, return a challenge — defer last_login_at until TOTP verified
    if user.totp_enabled:
        return await issue_2fa_challenge(user)

    user.last_login_at = datetime.now(timezone.utc)

    from app.utils.audit import record_audit
    await record_audit(db, user.id, "login", request)

    await db.commit()

    logger.info("login_success user=%s", user.id)
    return await issue_tokens(user, response, request)


@router.post("/refresh", summary="Refresh access token", response_model=TokenResponse)
async def refresh(
    response: Response,
    request: Request,
    body: RefreshRequest = RefreshRequest(),
    cookie_token: str | None = Cookie(default=None, alias="refresh_token"),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(refresh_rate_limit),
) -> dict:
    # CSRF guard for the cookie path: SameSite=strict alone isn't enough when
    # frontend and API share a parent domain. Require a custom header that
    # only same-origin JS (via fetch) can set; cross-site form submissions
    # cannot. Body-token clients (machine-to-machine) skip this. See
    # PRODUCTION_AUDIT SEC-H7.
    if cookie_token and not body.refresh_token:
        if not request.headers.get("X-Requested-With"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "CSRF_REQUIRED", "message": "X-Requested-With header required for cookie refresh"},
            )

    token = cookie_token or body.refresh_token
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "MISSING_TOKEN", "message": "Refresh token required"},
        )

    try:
        payload = decode_token(token)
        if payload.get("type") != "refresh" or not payload.get("sub"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "INVALID_TOKEN", "message": "Invalid token type"},
            )
    except HTTPException:
        # Forged / expired / wrong-type token: its own tight per-IP budget
        # (429 once exceeded), so scanning can't hide in the generous limits.
        await refresh_bad_token_rate_limit(request)
        raise

    user_id: str = payload["sub"]
    sid: str | None = payload.get("sid")
    await refresh_session_rate_limit(sid or f"user:{user_id}")

    state = await check_refresh_token(user_id, sid, token)
    if state in ("reused", "unknown"):
        if state == "reused":
            # An older token of a live session: possible theft. End that session
            # only — the user's other devices are unaffected.
            logger.warning("refresh_token_reuse user=%s sid=%s", user_id, sid)
            await revoke_refresh_session(user_id, sid)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "REFRESH_TOKEN_INVALID", "message": "Refresh token is invalid or has been reused"},
        )
    if state == "legacy":
        # Issued before per-session tokens: move it to a session of its own.
        await revoke_refresh_token(user_id)
        sid = None

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "USER_NOT_FOUND", "message": "User not found or inactive"},
        )

    if sid is None:  # legacy token: moved to a session of its own
        return await issue_tokens(user, response, request)
    # Rotate within the session: the presented token becomes the previous one.
    # A token still in grace (another tab rotated a moment ago) gets an access
    # token only — rotating again would turn the other tabs' tokens into
    # "reused" ones and end the session.
    return await refresh_tokens(user, response, sid, token, rotate=state == "current")


@router.post("/logout", summary="Log out and revoke refresh token", response_model=SuccessResponse)
async def logout(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
) -> dict:
    # End this session only (its refresh token and access tokens); the user's
    # other devices stay signed in. "Revoke all sessions" ends them all.
    sid = session_of(request)
    if sid:
        await revoke_refresh_session(str(current_user.id), sid)
    else:  # a token from before per-session tokens
        await blacklist_all_user_tokens(str(current_user.id))
        await revoke_refresh_token(str(current_user.id))
    response.delete_cookie(
        key="refresh_token",
        path="/api/v1/auth/refresh",
    )
    return {"status": "success", "data": None}


@router.post("/verify-email", summary="Verify email address with token", response_model=MessageResponse)
async def verify_email(
    body: VerifyEmailRequest,
    _: None = Depends(verify_email_rate_limit),
    db: AsyncSession = Depends(get_db),
) -> dict:
    payload = decode_token(body.token)

    if payload.get("type") != "verify":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_TOKEN", "message": "Invalid verification token"},
        )

    user_id: str = payload["sub"]

    if not await verify_verification_token(user_id, body.token):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "TOKEN_EXPIRED", "message": "Verification link has expired or already been used"},
        )

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "USER_NOT_FOUND", "message": "User not found"},
        )

    if user.is_verified:
        await revoke_verification_token(user_id)
        return {"status": "success", "message": "Email already verified"}

    user.is_verified = True
    await db.commit()
    await revoke_verification_token(user_id)

    return {"status": "success", "message": "Email verified successfully"}


@router.post("/resend-verification", summary="Resend verification email", response_model=MessageResponse)
async def resend_verification(
    current_user: User = Depends(get_current_user),
    _: None = Depends(resend_verification_rate_limit),
) -> dict:
    if current_user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "ALREADY_VERIFIED", "message": "Email is already verified"},
        )

    await _send_verification_email(current_user)

    return {"status": "success", "message": "Verification email sent"}


@router.post("/forgot-password", summary="Request a password reset email", response_model=MessageResponse)
async def forgot_password(
    body: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(forgot_password_rate_limit),
) -> dict:
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()

    # Always return success to prevent email enumeration.
    # Use constant-time response to prevent timing attacks.
    if not user or not user.is_active or not user.password_hash:
        # Simulate email sending delay to prevent timing-based enumeration
        await asyncio.sleep(0.5 + secrets.randbelow(500) / 1000)
        return {"status": "success", "message": "If that email is registered, a reset link has been sent"}

    token = create_password_reset_token(user.id, user.email)
    await store_password_reset_token(user.id, token)

    reset_url = f"{settings.FRONTEND_URL}/reset-password?token={token}"
    await send_email(
        to=user.email,
        subject="Reset your password — Heedpilot",
        html=(
            f"<h2>Password Reset</h2>"
            f"<p>You requested a password reset. Click the link below to set a new password:</p>"
            f'<p><a href="{reset_url}">Reset Password</a></p>'
            f"<p>This link expires in 1 hour.</p>"
            f"<p>If you didn't request this, you can safely ignore this email.</p>"
        ),
    )

    return {"status": "success", "message": "If that email is registered, a reset link has been sent"}


@router.post("/reset-password", summary="Reset password with token", response_model=MessageResponse)
async def reset_password(
    body: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(reset_password_rate_limit),
) -> dict:
    payload = decode_token(body.token)

    if payload.get("type") != "password_reset":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_TOKEN", "message": "Invalid password reset token"},
        )

    user_id: str = payload["sub"]

    if not await verify_password_reset_token(user_id, body.token):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "TOKEN_EXPIRED", "message": "Reset link has expired or already been used"},
        )

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "USER_NOT_FOUND", "message": "User not found"},
        )

    if not user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "SOCIAL_LOGIN", "message": "This account uses social login. Password reset is not available."},
        )

    user.password_hash = hash_password(body.new_password)
    await db.commit()

    # Revoke all tokens — force re-login after password reset
    await revoke_password_reset_token(user_id)
    await revoke_refresh_token(user_id)
    await blacklist_all_user_tokens(user_id)

    return {"status": "success", "message": "Password has been reset successfully"}


@router.post("/set-password", summary="Set password for OAuth-only accounts", response_model=MessageResponse)
async def set_password(
    body: SetPasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(set_password_rate_limit),
) -> dict:
    if current_user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "PASSWORD_ALREADY_SET", "message": "Account already has a password. Use change-password instead."},
        )

    # SEC-H2: if the account has 2FA enabled, require a fresh TOTP. Without
    # this, a stolen access token could permanently persist by adding a
    # password to an OAuth-only account and ignoring future OAuth revocation.
    if current_user.totp_enabled:
        from app.utils.crypto import decrypt_api_key_async
        import pyotp
        if not body.totp_code:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "TOTP_REQUIRED", "message": "Enter your 2FA code to set a password"},
            )
        try:
            totp_secret = await decrypt_api_key_async(current_user.totp_secret_encrypted) if current_user.totp_secret_encrypted else None
        except Exception:
            totp_secret = None
        if not totp_secret or not pyotp.TOTP(totp_secret).verify(body.totp_code, valid_window=1):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "INVALID_TOTP", "message": "Invalid 2FA code"},
            )

    current_user.password_hash = hash_password(body.new_password)
    await db.commit()

    # Revoke other sessions so a stolen token loses access after this change
    await revoke_refresh_token(current_user.id)
    await blacklist_all_user_tokens(current_user.id)

    logger.info("set_password user=%s totp_enabled=%s", current_user.id, current_user.totp_enabled)
    return {"status": "success", "message": "Password has been set successfully. Please log in again."}


# ── OAuth helpers ─────────────────────────────────────────────


async def _store_oauth_state(state: str) -> None:
    redis = await get_redis()
    await redis.setex(f"oauth_state:{state}", 300, "1")


async def _verify_oauth_state(state: str) -> bool:
    redis = await get_redis()
    result = await redis.getdel(f"oauth_state:{state}")
    return result is not None


async def _oauth_upsert_user(
    db: AsyncSession,
    *,
    provider: str,
    provider_id: str,
    email: str,
    name: str | None,
    avatar_url: str | None,
    _retry: int = 0,
) -> User:
    email = email.lower()  # one account per address, whatever the provider's case
    # 1. Returning user — match by oauth_accounts(provider, provider_id)
    result = await db.execute(
        select(User)
        .join(OAuthAccount, OAuthAccount.user_id == User.id)
        .where(OAuthAccount.provider == provider, OAuthAccount.provider_id == provider_id)
    )
    user = result.scalar_one_or_none()
    if user:
        user.last_login_at = datetime.now(timezone.utc)
        # Refresh the avatar from the social provider on each login, but never
        # clobber an avatar the user uploaded themselves (those are served from
        # our own "/users/.." path; provider avatars are absolute http(s) URLs).
        if avatar_url and not (user.avatar_url or "").startswith("/users/"):
            user.avatar_url = avatar_url
        await db.commit()
        return user

    # 2. Existing user with same email — link this provider if verified
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if user:
        if not user.is_verified:
            # Don't auto-link unverified accounts — potential takeover vector
            # Fire verification email in background (don't block error response)
            task = asyncio.create_task(_send_verification_email(user))
            task.add_done_callback(lambda t: t.exception() if not t.cancelled() else None)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "UNVERIFIED_ACCOUNT_EXISTS",
                    "message": (
                        "An unverified account with this email exists. "
                        "A new verification email has been sent. "
                        "Please verify your email first, then try again."
                    ),
                },
            )
        # Link new provider to existing verified account
        oauth_account = OAuthAccount(user_id=user.id, provider=provider, provider_id=provider_id)
        db.add(oauth_account)
        user.last_login_at = datetime.now(timezone.utc)
        # Refresh the avatar from the social provider on each login, but never
        # clobber an avatar the user uploaded themselves (those are served from
        # our own "/users/.." path; provider avatars are absolute http(s) URLs).
        if avatar_url and not (user.avatar_url or "").startswith("/users/"):
            user.avatar_url = avatar_url
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            if _retry >= 1:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Account linking conflict. Please try again.")
            return await _oauth_upsert_user(
                db, provider=provider, provider_id=provider_id,
                email=email, name=name, avatar_url=avatar_url, _retry=_retry + 1,
            )
        return user

    # 3. New user + new oauth_account
    user = User(
        email=email,
        password_hash=None,
        name=name,
        avatar_url=avatar_url,
        is_verified=True,
    )
    db.add(user)
    try:
        await db.flush()  # get user.id before creating OAuthAccount
    except IntegrityError:
        await db.rollback()
        if _retry >= 1:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Account creation conflict. Please try again.")
        return await _oauth_upsert_user(
            db, provider=provider, provider_id=provider_id,
            email=email, name=name, avatar_url=avatar_url, _retry=_retry + 1,
        )
    oauth_account = OAuthAccount(user_id=user.id, provider=provider, provider_id=provider_id)
    db.add(oauth_account)
    await db.commit()
    await db.refresh(user)
    return user


# ── Google OAuth ──────────────────────────────────────────────


@router.get("/google", summary="Start Google OAuth flow")
async def google_oauth() -> RedirectResponse:
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="Google OAuth not configured")

    state = secrets.token_urlsafe(32)
    await _store_oauth_state(state)

    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": f"{settings.FRONTEND_URL}/auth/callback",
        "response_type": "code",
        "scope": "openid email profile",
        "state": f"google:{state}",
        "access_type": "offline",
        "prompt": "select_account",
    }
    query = "&".join(f"{k}={httpx.URL('', params={k: v}).params}" for k, v in params.items())
    return RedirectResponse(f"https://accounts.google.com/o/oauth2/v2/auth?{query}")


@router.post("/google/callback", summary="Google OAuth callback", response_model=TokenResponse)
async def google_callback(
    request: Request,
    code: str = Query(max_length=4096),
    state: str = Query(max_length=4096),
    response: Response = None,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(oauth_callback_rate_limit),
) -> dict:
    if not state.startswith("google:"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid state")

    actual_state = state[len("google:"):]
    if not await _verify_oauth_state(actual_state):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired OAuth state")

    # Exchange code for tokens
    async with httpx.AsyncClient(timeout=10) as client:
        token_resp = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": f"{settings.FRONTEND_URL}/auth/callback",
                "grant_type": "authorization_code",
            },
        )
        if token_resp.status_code != 200:
            logger.warning("oauth_failed provider=google error=token_exchange status=%d", token_resp.status_code)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Failed to exchange code with Google")

        tokens = token_resp.json()
        access_token = tokens["access_token"]

        # Fetch user profile
        profile_resp = await client.get(
            "https://www.googleapis.com/oauth2/v2/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if profile_resp.status_code != 200:
            logger.warning("oauth_failed provider=google error=profile_fetch status=%d", profile_resp.status_code)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Failed to fetch Google profile")

        profile = profile_resp.json()

    email = profile.get("email")
    if not email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Google account has no email")

    user = await _oauth_upsert_user(
        db,
        provider="google",
        provider_id=str(profile["id"]),
        email=email,
        name=profile.get("name"),
        avatar_url=profile.get("picture"),
    )

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account has been disabled")

    # If 2FA is enabled, require TOTP verification before issuing tokens
    if user.totp_enabled:
        return await issue_2fa_challenge(user, provider="google")

    from app.utils.audit import record_audit
    await record_audit(db, user.id, "login", request, details="google")
    await db.commit()
    logger.info("oauth_login provider=google user=%s", user.id)
    return await issue_tokens(user, response, request)


# ── GitHub OAuth ──────────────────────────────────────────────


@router.get("/github", summary="Start GitHub OAuth flow")
async def github_oauth() -> RedirectResponse:
    if not settings.GITHUB_CLIENT_ID:
        raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="GitHub OAuth not configured")

    state = secrets.token_urlsafe(32)
    await _store_oauth_state(state)

    params = {
        "client_id": settings.GITHUB_CLIENT_ID,
        "redirect_uri": f"{settings.FRONTEND_URL}/auth/callback",
        "scope": "read:user user:email",
        "state": f"github:{state}",
    }
    query = "&".join(f"{k}={httpx.URL('', params={k: v}).params}" for k, v in params.items())
    return RedirectResponse(f"https://github.com/login/oauth/authorize?{query}")


@router.post("/github/callback", summary="GitHub OAuth callback", response_model=TokenResponse)
async def github_callback(
    request: Request,
    code: str = Query(max_length=4096),
    state: str = Query(max_length=4096),
    response: Response = None,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(oauth_callback_rate_limit),
) -> dict:
    if not state.startswith("github:"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid state")

    actual_state = state[len("github:"):]
    if not await _verify_oauth_state(actual_state):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired OAuth state")

    # Exchange code for access token
    async with httpx.AsyncClient(timeout=10) as client:
        token_resp = await client.post(
            "https://github.com/login/oauth/access_token",
            json={
                "client_id": settings.GITHUB_CLIENT_ID,
                "client_secret": settings.GITHUB_CLIENT_SECRET,
                "code": code,
                "redirect_uri": f"{settings.FRONTEND_URL}/auth/callback",
            },
            headers={"Accept": "application/json"},
        )
        if token_resp.status_code != 200:
            logger.warning("oauth_failed provider=github error=token_exchange status=%d", token_resp.status_code)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Failed to exchange code with GitHub")

        tokens = token_resp.json()
        access_token = tokens.get("access_token")
        if not access_token:
            logger.warning("oauth_failed provider=github error=no_access_token")
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="GitHub did not return access token")

        headers = {"Authorization": f"Bearer {access_token}", "Accept": "application/json"}

        # Fetch user profile
        profile_resp = await client.get("https://api.github.com/user", headers=headers)
        if profile_resp.status_code != 200:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Failed to fetch GitHub profile")
        profile = profile_resp.json()

        # Fetch primary email (may not be in profile)
        email = profile.get("email")
        if not email:
            emails_resp = await client.get("https://api.github.com/user/emails", headers=headers)
            if emails_resp.status_code == 200:
                for e in emails_resp.json():
                    if e.get("primary") and e.get("verified"):
                        email = e["email"]
                        break

    if not email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="GitHub account has no verified email")

    user = await _oauth_upsert_user(
        db,
        provider="github",
        provider_id=str(profile["id"]),
        email=email,
        name=profile.get("name") or profile.get("login"),
        avatar_url=profile.get("avatar_url"),
    )

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account has been disabled")

    # If 2FA is enabled, require TOTP verification before issuing tokens
    if user.totp_enabled:
        return await issue_2fa_challenge(user, provider="github")

    from app.utils.audit import record_audit
    await record_audit(db, user.id, "login", request, details="github")
    await db.commit()
    logger.info("oauth_login provider=github user=%s", user.id)
    return await issue_tokens(user, response, request)
