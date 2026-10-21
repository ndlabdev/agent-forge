import logging
import mimetypes
import re
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import and_, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

from app.core.agent_access import Access, accessible_agents
from app.api.deps import get_current_user
from app.config import get_settings
from app.core.database import get_db
from app.core.llm_router import TIER_CONCURRENT_LIMITS
from app.core.marketplace_safety import shown_name
from app.core.rate_limit import change_password_rate_limit, check_rate_limit, test_email_rate_limit
from app.core.redis_client import revoke_refresh_token
from app.models.agent import Agent
from app.models.agent_schedule import AgentSchedule
from app.models.notification import Notification
from app.models.notification_setting import NotificationSetting
from app.models.run import Run, RunStatus
from app.models.user import User
from app.models.user_api_key import UserApiKey
from app.schemas.responses import MessageResponse, QuotasResponse, UserResponse
from app.schemas.user import ChangePasswordRequest, DeleteAccountRequest, UserOut, UserUpdate
from app.services import user_service
from app.utils.email import send_email
from app.utils.security import hash_password, verify_password
from app.utils.storage import generate_download_url, get_storage, LocalStorageBackend

settings = get_settings()
router = APIRouter()

# Avatars are a tight subset of the general upload allowlist.
_AVATAR_ALLOWED_TYPES = frozenset({"image/png", "image/jpeg", "image/webp"})
_AVATAR_MAX_BYTES = 2 * 1024 * 1024  # 2MB
_AVATAR_FILENAME_RE = re.compile(r"^[a-zA-Z0-9._-]+$")


async def _build_user_out(user: User, db: AsyncSession) -> UserOut:
    """Build UserOut with has_password and oauth_providers from oauth_accounts table."""
    providers_map = await user_service.get_oauth_providers(db, [user.id])
    out = UserOut.model_validate(user)
    out.has_password = user.password_hash is not None
    out.oauth_providers = providers_map.get(user.id, [])
    out.shown_as = shown_name(user)
    return out


@router.get("/me", summary="Get current user profile", response_model=UserResponse)
async def get_me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return {
        "status": "success",
        "data": await _build_user_out(current_user, db),
    }


@router.patch("/me", summary="Update current user profile", response_model=UserResponse)
async def update_profile(
    body: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if body.name is not None:
        current_user.name = body.name
    if body.email_notifications is not None:
        current_user.email_notifications = body.email_notifications
    if body.email_digest is not None:
        current_user.email_digest = body.email_digest
    if body.email_report_frequency is not None:
        current_user.email_report_frequency = body.email_report_frequency
    if body.public_name is not None:
        current_user.public_name = body.public_name or None

    await db.commit()
    await db.refresh(current_user)

    return {
        "status": "success",
        "data": await _build_user_out(current_user, db),
    }


@router.post("/me/avatar", summary="Upload a profile avatar", response_model=UserResponse)
async def upload_avatar(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await check_rate_limit(f"rl:avatar:{current_user.id}", limit=10, window_seconds=60)

    if file.content_type not in _AVATAR_ALLOWED_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_IMAGE", "message": "Avatar must be a PNG, JPEG, or WebP image"},
        )

    storage = get_storage()
    # One avatar per user — clear any prior uploaded file before saving the new one.
    await storage.delete_dir(f"{current_user.id}/avatar")

    try:
        meta = await storage.save(current_user.id, "avatar", file, max_bytes=_AVATAR_MAX_BYTES)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_IMAGE", "message": str(e)},
        )

    storage_name = meta["storage_path"].rsplit("/", 1)[-1]
    # Relative to the API base; the random file id in the name busts browser cache.
    current_user.avatar_url = f"/users/{current_user.id}/avatar/{storage_name}"
    await db.commit()
    await db.refresh(current_user)

    return {"status": "success", "data": await _build_user_out(current_user, db)}


@router.delete("/me/avatar", summary="Remove the profile avatar", response_model=UserResponse)
async def remove_avatar(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await get_storage().delete_dir(f"{current_user.id}/avatar")
    current_user.avatar_url = None
    await db.commit()
    await db.refresh(current_user)

    return {"status": "success", "data": await _build_user_out(current_user, db)}


@router.get(
    "/{user_id}/avatar/{filename}",
    summary="Serve a user's uploaded avatar (public)",
    response_model=None,
)
async def get_avatar(
    user_id: str,
    filename: str,
) -> FileResponse | RedirectResponse:
    # Public by design (loadable in <img>; the random file id makes the path
    # unguessable). Avatars are meant to be displayed, like an OAuth picture URL.
    if not _AVATAR_FILENAME_RE.match(filename):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_PATH", "message": "Invalid file path"},
        )

    relative_path = f"{user_id}/avatar/{filename}"
    media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    if not media_type.startswith("image/"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Avatar not found"},
        )

    backend = get_storage()

    # S3 backend: redirect to a presigned URL.
    if not isinstance(backend, LocalStorageBackend):
        url = await generate_download_url(relative_path, filename)
        if url:
            return RedirectResponse(url=url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Avatar not found"},
        )

    # Local backend: serve inline from disk with a path-traversal guard.
    upload_root = Path(get_settings().UPLOAD_DIR).resolve()
    file_path = (upload_root / user_id / "avatar" / filename).resolve()
    try:
        file_path.relative_to(upload_root)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_PATH", "message": "Invalid file path"},
        )
    if not file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Avatar not found"},
        )

    return FileResponse(
        path=file_path,
        media_type=media_type,
        headers={
            "Cache-Control": "private, max-age=300",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/me/change-password", summary="Change account password", response_model=MessageResponse)
async def change_password(
    body: ChangePasswordRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(change_password_rate_limit),
) -> dict:
    if not current_user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "SOCIAL_LOGIN", "message": "This account uses social login. Password change is not available."},
        )

    if not verify_password(body.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_PASSWORD", "message": "Current password is incorrect"},
        )

    current_user.password_hash = hash_password(body.new_password)

    from app.utils.audit import record_audit
    await record_audit(db, str(current_user.id), "password_changed", request)

    await db.commit()

    # Sign out every other device; this session stays signed in.
    from app.api.v1._auth_helpers import session_of
    await revoke_refresh_token(str(current_user.id), except_sid=session_of(request))
    logger.info("password_changed user=%s", current_user.id)

    return {"status": "success", "message": "Password updated"}


@router.get("/me/quotas", summary="Get current usage quotas and limits", response_model=QuotasResponse)
async def get_quotas(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    concurrent_limit = TIER_CONCURRENT_LIMITS.get(current_user.tier, 3)

    active_runs = (await db.execute(
        select(func.count()).select_from(Run).where(
            and_(Run.user_id == current_user.id, Run.status.in_(RunStatus.COUNTED))
        )
    )).scalar() or 0

    total_agents = (await db.execute(
        select(func.count()).select_from(Agent).where(
            and_(accessible_agents(current_user.id, Access.USE), Agent.is_active.is_(True))
        )
    )).scalar() or 0

    total_schedules = (await db.execute(
        select(func.count()).select_from(AgentSchedule).where(
            AgentSchedule.user_id == current_user.id
        )
    )).scalar() or 0

    # Monthly credits by plan — sourced from billing PLAN_CONFIG (single source
    # of truth) so the displayed allowance can't drift from what's granted.
    from app.api.v1.billing import PLAN_CONFIG
    monthly_credits = {
        "free": 0,
        "pro": PLAN_CONFIG["pro"]["monthly_credits"],
        "business": PLAN_CONFIG["business"]["monthly_credits"],
    }

    return {
        "status": "success",
        "data": {
            "tier": current_user.tier,
            "credits": {
                "current": current_user.credits,
                "monthly_allowance": monthly_credits.get(current_user.tier, 0),
            },
            "concurrent_runs": {
                "current": active_runs,
                "limit": concurrent_limit,
            },
            "agents": {
                "current": total_agents,
            },
            "schedules": {
                "current": total_schedules,
                "limit_per_agent": 5,
            },
        },
    }


@router.post("/me/test-email", summary="Send a test email to verify delivery", response_model=MessageResponse)
async def send_test_email(
    current_user: User = Depends(get_current_user),
    _: None = Depends(test_email_rate_limit),
) -> dict:
    """Send a test email to the current user's email address."""
    if not current_user.email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NO_EMAIL", "message": "No email address on file"},
        )

    html = f"""
    <div style="font-family:-apple-system,sans-serif;max-width:500px;margin:0 auto">
      <h2 style="color:#111827">Test Email from Heedpilot</h2>
      <p style="color:#6b7280">This is a test email to confirm that email delivery is working correctly for your account.</p>
      <p style="color:#6b7280">If you received this, your email notifications are properly configured.</p>
      <p style="margin-top:24px">
        <a href="{settings.FRONTEND_URL}/settings/notifications"
           style="display:inline-block;padding:10px 20px;background:#6366f1;color:#fff;border-radius:8px;text-decoration:none;font-weight:500">
          Notification Settings
        </a>
      </p>
    </div>
    """

    await send_email(current_user.email, "Heedpilot — Test Email", html)
    logger.info("test_email_sent user=%s", current_user.id)

    return {"status": "success", "message": "Test email sent"}


@router.post("/me/revoke-sessions", summary="Revoke all active sessions", response_model=MessageResponse)
async def revoke_all_sessions(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    from app.utils.audit import record_audit
    await record_audit(db, str(current_user.id), "sessions_revoked", request)
    await db.commit()

    await revoke_refresh_token(str(current_user.id))
    logger.info("sessions_revoked user=%s", current_user.id)
    return {"status": "success", "message": "All sessions have been revoked. Please log in again."}


@router.delete("/me", summary="Permanently delete account", response_model=MessageResponse)
async def delete_account(
    body: DeleteAccountRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Verify password for password-based accounts
    if current_user.password_hash:
        if not body.password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "PASSWORD_REQUIRED", "message": "Password is required to delete account"},
            )
        if not verify_password(body.password, current_user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INVALID_PASSWORD", "message": "Password is incorrect"},
            )

    user_id = str(current_user.id)

    # Refuse while the user still owns an organization: organizations.owner_id is
    # ON DELETE CASCADE, so deleting the user would hard-wipe the whole org and
    # every other member's data (memberships, assignments, org activity) —
    # bypassing the soft org-delete flow. Force transfer/deletion of orgs first.
    from app.models.organization import Organization
    owned_orgs = (await db.execute(
        select(func.count()).select_from(Organization).where(
            and_(Organization.owner_id == user_id, Organization.is_active == True)  # noqa: E712
        )
    )).scalar() or 0
    if owned_orgs:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "OWNS_ORGANIZATIONS",
                "message": f"You still own {owned_orgs} organization(s). Transfer ownership or delete them before deleting your account.",
            },
        )

    # Belt-and-suspenders: these FKs to users.id are already ON DELETE CASCADE,
    # so the explicit deletes below are redundant — kept as an explicit ordering
    # safety net. (Do NOT assume a new user-child table is covered by this loop.)
    await db.execute(delete(Run).where(Run.user_id == user_id))
    await db.execute(delete(Notification).where(Notification.user_id == user_id))
    await db.execute(delete(NotificationSetting).where(NotificationSetting.user_id == user_id))

    # Delete user (CASCADE handles: agents, schedules, api_keys, credit_transactions, etc.)
    await db.delete(current_user)
    await db.commit()

    # Revoke tokens
    await revoke_refresh_token(user_id)

    logger.info("account_deleted user=%s", user_id)
    return {"status": "success", "message": "Account permanently deleted"}
