import logging
import mimetypes
import re
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import and_, delete, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

from app.core.agent_access import Access, accessible_agents
from app.api.deps import get_current_user
from app.config import get_settings
from app.core.database import get_db
from app.core.llm_router import TIER_CONCURRENT_LIMITS
from app.core.marketplace_safety import shown_name
from app.core.rate_limit import change_password_rate_limit, check_rate_limit, test_email_rate_limit
from app.core.redis_client import list_sessions, revoke_refresh_session, revoke_refresh_token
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
from app.utils.security import hash_password, hash_token, verify_password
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
    if body.timezone is not None:
        current_user.timezone = body.timezone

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
    others_only: bool = Query(default=False, description="Keep this device signed in"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    from app.api.v1._auth_helpers import session_of
    from app.utils.audit import record_audit
    keep = session_of(request) if others_only else None
    await record_audit(db, str(current_user.id), "sessions_revoked", request,
                       details="every other device" if keep else None)
    await db.commit()

    await revoke_refresh_token(str(current_user.id), except_sid=keep)
    logger.info("sessions_revoked user=%s others_only=%s", current_user.id, bool(keep))
    if keep:
        return {"status": "success", "message": "Signed out of every other device."}
    return {"status": "success", "message": "All sessions have been revoked. Please log in again."}


def _session_id(sid: str) -> str:
    """What the app calls a session: a digest of its sid, which stays server-side."""
    return hash_token(f"session:{sid}")[:24]


def _when(ts: str | None) -> datetime | None:
    return datetime.fromtimestamp(int(ts), timezone.utc) if ts and ts.isdigit() else None


@router.get("/me/sessions", summary="Where you are signed in")
async def list_my_sessions(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Your live sessions, this one first, then by last activity: the device
    (from its browser), the address and time it signed in from, and when it
    was last active (its last token refresh, so within 15 minutes). Sessions
    from before devices were recorded have no device."""
    from app.api.v1._auth_helpers import session_of
    from app.utils.user_agent import describe
    current = session_of(request)
    items = [{
        "id": _session_id(s["sid"]),
        "current": s["sid"] == current,
        "device": describe(s.get("ua")),
        "ip": s.get("ip") or None,
        "signed_in_at": _when(s.get("at")),
        "last_active_at": _when(s.get("rot")),
    } for s in await list_sessions(str(current_user.id))]
    items.sort(key=lambda i: (not i["current"], -(i["last_active_at"].timestamp() if i["last_active_at"] else 0)))
    return {"status": "success", "data": items}


class _SessionIds(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=500)


@router.post("/me/sessions/sign-out", summary="Sign out some of your sessions")
async def sign_out_sessions(
    body: _SessionIds,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Ends those sessions at once: their refresh tokens, and the access tokens
    they issued. Never this one — that is Log out. The app sends a device's
    sessions together (one browser signed in several times)."""
    from app.api.v1._auth_helpers import session_of
    from app.utils.audit import record_audit
    from app.utils.user_agent import describe
    user_id = str(current_user.id)
    current = session_of(request)
    wanted = set(body.ids)
    found = [s for s in await list_sessions(user_id) if _session_id(s["sid"]) in wanted]
    ending = [s for s in found if s["sid"] != current]
    if not ending:
        if found:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, {"code": "CURRENT_SESSION", "message": "This is the device you're using: log out instead"})
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "SESSION_NOT_FOUND", "message": "Already signed out"})
    for s in ending:
        await revoke_refresh_session(user_id, s["sid"])
    first = ending[0]
    device = describe(first.get("ua")) or "A device signed in earlier"
    where = f"{device} ({first['ip']})" if first.get("ip") else device
    many = f", {len(ending)} sessions" if len(ending) > 1 else ""
    await record_audit(db, user_id, "session_revoked", request, details=f"{where}{many}")
    await db.commit()
    logger.info("sessions_signed_out user=%s count=%d", user_id, len(ending))
    return {"status": "success", "data": {"signed_out": len(ending)}}


@router.get("/me/settings-summary", summary="What Settings shows next to each item")
async def settings_summary(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """One look at your settings (docs/SETTINGS_PLAN.md S3): two-factor, keys,
    secrets, trace export, credit alerts, failed sign-ins, the organization
    you work in — counted in one query, plus your sessions."""
    from datetime import timedelta
    from app.api.deps import get_active_org
    from app.api.v1.usage_alerts import _DEFAULTS
    from app.models.audit_log import AuditLog
    from app.models.platform_api_key import PlatformApiKey
    from app.models.secret import Secret
    from app.models.trace_export import TraceExport
    from app.models.usage_alert import UsageAlert
    from app.models.org_member import OrgMember

    from app.core.org_scope import seen_org
    uid = current_user.id
    org_data = await get_active_org(current_user, db)
    org_id = org_data[1].id if org_data else None
    shared_org = seen_org(org_data)  # a viewer doesn't see the organization's secrets

    def n(stmt):
        return stmt.scalar_subquery()

    since = datetime.now(timezone.utc) - timedelta(days=30)
    row = (await db.execute(select(
        n(select(func.count()).select_from(UserApiKey).where(UserApiKey.user_id == uid, UserApiKey.is_active.is_(True))),
        n(select(func.count()).select_from(Secret).where(Secret.user_id == uid, Secret.org_id.is_(None))),
        n(select(func.count()).select_from(Secret).where(Secret.org_id == shared_org)) if shared_org else literal(0),
        n(select(func.count()).select_from(PlatformApiKey).where(PlatformApiKey.user_id == uid, PlatformApiKey.is_active.is_(True))),
        n(select(func.count()).select_from(TraceExport).where(TraceExport.user_id == uid, TraceExport.enabled.is_(True))),
        n(select(func.count()).select_from(AuditLog).where(
            AuditLog.user_id == uid, AuditLog.action == "login_failed", AuditLog.created_at >= since)),
        n(select(func.count()).select_from(OrgMember).where(OrgMember.org_id == org_id)) if org_id else literal(0),
    ))).one()
    alert = (await db.execute(select(UsageAlert).where(UsageAlert.user_id == uid))).scalar_one_or_none() or _DEFAULTS
    sessions = await list_sessions(str(uid))
    return {"status": "success", "data": {
        "two_factor": bool(current_user.totp_enabled),
        "has_password": current_user.password_hash is not None,
        "provider_keys": row[0],
        "secrets": row[1],
        "org_secrets": row[2],
        "platform_keys": row[3],
        "trace_exports": row[4],
        "failed_sign_ins_30d": row[5],
        "sessions": len(sessions),
        "credits": current_user.credits,
        "low_credit": alert.low_credit_threshold if alert.low_credit_enabled else None,
        "monthly_budget": alert.monthly_budget_limit if alert.monthly_budget_enabled else None,
        "email_notifications": current_user.email_notifications,
        "email_digest": current_user.email_digest,
        "timezone": current_user.timezone,
        "org": {"id": org_id, "name": org_data[1].name, "role": org_data[0].role, "members": row[6]} if org_data else None,
    }}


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
