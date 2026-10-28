import asyncio
import base64
import hmac
import io
import logging
import secrets
from datetime import datetime, timezone

import pyotp
import qrcode
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.v1._auth_helpers import issue_tokens, require_password
from app.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import totp_setup_rate_limit, totp_verify_rate_limit
from app.core.redis_client import (
    revoke_2fa_session,
    verify_and_revoke_2fa_session,
)
from app.models.user import User
from app.schemas.auth import (
    TwoFactorBackupCodesData,
    TwoFactorBackupVerifyRequest,
    TwoFactorConfirmRequest,
    TwoFactorDisableRequest,
    TwoFactorSetupData,
    TwoFactorSetupRequest,
    TwoFactorVerifyRequest,
)
from app.schemas.responses import (
    MessageResponse,
    TwoFactorBackupCodesResponse,
    TwoFactorSetupResponse,
    TokenResponse,
)
from app.utils.audit import record_audit
from app.utils.crypto import decrypt_api_key_async, encrypt_api_key
from app.utils.security import decode_token, hash_token

logger = logging.getLogger(__name__)
router = APIRouter()
settings = get_settings()

_BACKUP_CODE_COUNT = 10
_APP_NAME = "Heedpilot"


def _generate_backup_codes(count: int = _BACKUP_CODE_COUNT) -> list[str]:
    return [secrets.token_hex(8).upper() for _ in range(count)]


def _hash_backup_codes(codes: list[str]) -> list[str]:
    return [hash_token(c.upper()) for c in codes]


def _verify_backup_code(code: str, hashed_codes: list[str]) -> int | None:
    target = hash_token(code.upper())
    found_idx: int | None = None
    for i, stored in enumerate(hashed_codes):
        if hmac.compare_digest(target, stored):
            found_idx = i
    return found_idx


def _generate_qr_code(otpauth_url: str) -> str:
    img = qrcode.make(otpauth_url, box_size=6, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


async def _consume_2fa_session(session_token: str) -> User:
    """Decode, atomically verify+revoke 2FA session, and return the active user."""
    payload = decode_token(session_token)
    if payload.get("type") != "2fa_session":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "Invalid 2FA session token"},
        )

    user_id = payload["sub"]

    if not await verify_and_revoke_2fa_session(user_id, session_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "SESSION_EXPIRED", "message": "2FA session has expired. Please log in again."},
        )

    return user_id


async def _get_active_2fa_user(db: AsyncSession, user_id: str) -> User:
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "USER_NOT_FOUND", "message": "User not found or inactive"},
        )
    if not user.totp_enabled or not user.totp_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "2FA_NOT_ENABLED", "message": "2FA is not enabled for this account"},
        )
    return user


# ── Setup 2FA ──────────────────────────────────────────────────


@router.post("/2fa/setup", summary="Begin 2FA setup — returns QR code", response_model=TwoFactorSetupResponse)
async def setup_2fa(
    body: TwoFactorSetupRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(totp_setup_rate_limit),
) -> dict:
    if current_user.totp_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "2FA_ALREADY_ENABLED", "message": "Two-factor authentication is already enabled"},
        )

    await asyncio.to_thread(require_password, current_user, body.password)

    secret = pyotp.random_base32()
    totp = pyotp.TOTP(secret)
    otpauth_url = totp.provisioning_uri(name=current_user.email, issuer_name=_APP_NAME)
    qr_code = await asyncio.to_thread(_generate_qr_code, otpauth_url)

    # Store encrypted secret temporarily (not yet confirmed)
    current_user.totp_secret = encrypt_api_key(secret)
    await db.commit()

    logger.info("2fa_setup_started user=%s", current_user.id)

    return {
        "status": "success",
        "data": TwoFactorSetupData(
            secret=secret,
            otpauth_url=otpauth_url,
            qr_code=qr_code,
        ).model_dump(),
    }


@router.post("/2fa/confirm", summary="Confirm 2FA setup with TOTP code", response_model=TwoFactorBackupCodesResponse)
async def confirm_2fa(
    body: TwoFactorConfirmRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(totp_setup_rate_limit),
) -> dict:
    if current_user.totp_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "2FA_ALREADY_ENABLED", "message": "Two-factor authentication is already enabled"},
        )

    if not current_user.totp_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "2FA_NOT_INITIATED", "message": "Start 2FA setup first"},
        )

    secret = await decrypt_api_key_async(current_user.totp_secret)
    totp = pyotp.TOTP(secret)

    if not totp.verify(body.code, valid_window=1):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_CODE", "message": "Invalid verification code. Please try again."},
        )

    # Generate backup codes
    backup_codes = _generate_backup_codes()
    current_user.backup_codes = _hash_backup_codes(backup_codes)
    current_user.totp_enabled = True

    await record_audit(db, current_user.id, "2fa_enabled", request)

    await db.commit()

    logger.info("2fa_enabled user=%s", current_user.id)

    return {
        "status": "success",
        "data": TwoFactorBackupCodesData(backup_codes=backup_codes).model_dump(),
    }


# ── Disable 2FA ────────────────────────────────────────────────


@router.post("/2fa/disable", summary="Disable 2FA", response_model=MessageResponse)
async def disable_2fa(
    body: TwoFactorDisableRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(totp_setup_rate_limit),
) -> dict:
    if not current_user.totp_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "2FA_NOT_ENABLED", "message": "Two-factor authentication is not enabled"},
        )

    await asyncio.to_thread(require_password, current_user, body.password)

    current_user.totp_enabled = False
    current_user.totp_secret = None
    current_user.backup_codes = None

    await record_audit(db, current_user.id, "2fa_disabled", request)

    await db.commit()

    logger.info("2fa_disabled user=%s", current_user.id)
    return {"status": "success", "message": "Two-factor authentication has been disabled"}


# ── Regenerate backup codes ──────────────────────────────────


@router.post("/2fa/backup-codes", summary="Regenerate backup codes", response_model=TwoFactorBackupCodesResponse)
async def regenerate_backup_codes(
    body: TwoFactorDisableRequest,  # reuse — requires password
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(totp_setup_rate_limit),
) -> dict:
    if not current_user.totp_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "2FA_NOT_ENABLED", "message": "Two-factor authentication is not enabled"},
        )

    await asyncio.to_thread(require_password, current_user, body.password)

    backup_codes = _generate_backup_codes()
    current_user.backup_codes = _hash_backup_codes(backup_codes)
    await db.commit()

    logger.info("2fa_backup_codes_regenerated user=%s", current_user.id)

    return {
        "status": "success",
        "data": TwoFactorBackupCodesData(backup_codes=backup_codes).model_dump(),
    }


# ── Verify 2FA during login ──────────────────────────────────


@router.post("/2fa/verify", summary="Complete login with TOTP code", response_model=TokenResponse)
async def verify_2fa(
    body: TwoFactorVerifyRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(totp_verify_rate_limit),
) -> dict:
    user_id = await _consume_2fa_session(body.session_token)
    user = await _get_active_2fa_user(db, user_id)

    try:
        secret = await decrypt_api_key_async(user.totp_secret)
    except Exception:
        logger.error("2fa_decrypt_failed user=%s", user_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"code": "2FA_ERROR", "message": "2FA configuration error. Please contact support."},
        )

    totp = pyotp.TOTP(secret)

    if not totp.verify(body.code, valid_window=1):
        # The password was right; a wrong code is worth the owner knowing.
        await record_audit(db, user.id, "login_failed", request, details="wrong two-factor code")
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CODE", "message": "Invalid verification code"},
        )

    # Record login after successful 2FA
    user.last_login_at = datetime.now(timezone.utc)
    await record_audit(db, user.id, "login", request, details="two-factor code")
    await db.commit()

    logger.info("2fa_verify_success user=%s", user_id)

    return await issue_tokens(user, response, request)


@router.post("/2fa/verify-backup", summary="Complete login with backup code", response_model=TokenResponse)
async def verify_2fa_backup(
    body: TwoFactorBackupVerifyRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(totp_verify_rate_limit),
) -> dict:
    user_id = await _consume_2fa_session(body.session_token)
    user = await _get_active_2fa_user(db, user_id)

    if not user.backup_codes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_BACKUP_CODES", "message": "No backup codes available"},
        )

    idx = _verify_backup_code(body.backup_code, user.backup_codes)
    if idx is None:
        await record_audit(db, user.id, "login_failed", request, details="wrong backup code")
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CODE", "message": "Invalid backup code"},
        )

    # Remove used backup code — assign new list to trigger SQLAlchemy JSONB change detection
    codes = list(user.backup_codes)
    codes.pop(idx)
    user.backup_codes = codes

    # Record login after successful 2FA
    user.last_login_at = datetime.now(timezone.utc)
    await record_audit(db, user.id, "login", request, details="backup code")
    await db.commit()

    logger.info("2fa_backup_verify_success user=%s remaining_codes=%d", user_id, len(codes))

    return await issue_tokens(user, response, request)
