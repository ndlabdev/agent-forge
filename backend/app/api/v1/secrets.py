import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_active_org, get_current_user
from app.core import org_scope
from app.core.database import get_db
from app.core.rate_limit import secret_create_rate_limit
from app.models.user import User
from app.models.secret import Secret
from app.schemas.secret import SecretCreate, SecretUpdate, SecretOut
from app.schemas.responses import SecretResponse, SecretListResponse
from app.utils.activity import record_activity
from app.utils.audit import record_audit
from app.utils.crypto import encrypt_api_key


logger = logging.getLogger(__name__)
router = APIRouter()

SECRETS_LIMIT = 50


async def _org_of(user: User, db: AsyncSession) -> str | None:
    """The organization the person is in and has selected — checked, not just
    users.active_org_id (core/org_scope.visible)."""
    org_data = await get_active_org(user, db)
    return org_data[1].id if org_data else None


async def _org_seen(user: User, db: AsyncSession) -> str | None:
    """Whose secrets show in the person's lists besides their own: the selected
    organization's — not to a viewer (core/org_scope.seen_org)."""
    return org_scope.seen_org(await get_active_org(user, db))


async def _out(db: AsyncSession, user: User, secrets: list[Secret]) -> list[dict]:
    """The secrets as the person sees them: whose they are, and whether they
    may change them (one role lookup per organization, not per secret)."""
    roles: dict[str, bool] = {}
    out = []
    for secret in secrets:
        if secret.org_id is None:
            manage = secret.user_id == user.id
        else:
            if secret.org_id not in roles:
                roles[secret.org_id] = await org_scope.org_role(db, user.id, secret.org_id) in org_scope.MANAGERS
            manage = roles[secret.org_id]
        data = SecretOut.model_validate(secret).model_dump()
        data["scope"] = "org" if secret.org_id else "personal"
        data["can_manage"] = manage
        data["added_by_you"] = secret.user_id == user.id
        out.append(data)
    return out


async def _get_secret_or_404(secret_id: str, user: User, db: AsyncSession) -> Secret:
    org_id = await _org_seen(user, db)
    result = await db.execute(
        select(Secret).where(Secret.id == secret_id, org_scope.visible(Secret, user.id, org_id))
    )
    secret = result.scalar_one_or_none()
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "SECRET_NOT_FOUND", "message": "Secret not found"},
        )
    return secret


async def _managed_secret(secret_id: str, user: User, db: AsyncSession) -> Secret:
    """A secret the person may change: theirs, or as the organization's owner or admin."""
    secret = await _get_secret_or_404(secret_id, user, db)
    if not await org_scope.can_manage(db, user.id, secret):
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "ORG_ADMIN_REQUIRED",
            "message": "Only the organization's owner or an admin can change its secrets"})
    return secret


async def _log(db: AsyncSession, user: User, secret: Secret, event: str, what: str) -> None:
    """A secret changed: the Activity page of its space says who and which (never the value)."""
    await record_activity(db, org_id=secret.org_id, actor_id=user.id, event_type=f"secret.{event}",
                          target_type="secret", target_id=secret.id, target_name=secret.name,
                          summary=f"{what} the secret {secret.name}")


@router.get("", summary="List secrets", response_model=SecretListResponse)
async def list_secrets(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    org_id = await _org_seen(current_user, db)
    result = await db.execute(
        select(Secret)
        .where(org_scope.visible(Secret, current_user.id, org_id))
        .order_by(Secret.created_at.desc())
        .limit(SECRETS_LIMIT)
    )
    secrets = list(result.scalars().all())
    return {"status": "success", "data": await _out(db, current_user, secrets)}


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create a secret", response_model=SecretResponse)
async def create_secret(
    body: SecretCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(secret_create_rate_limit),
) -> dict:
    # Yours unless you choose to give it to the organization (owner / admin only).
    org_id = None
    if body.share_with_org:
        org_id = await _org_of(current_user, db)
        if not await org_scope.can_share_with_org(db, current_user.id, org_id):
            raise HTTPException(status.HTTP_403_FORBIDDEN, {
                "code": "ORG_ADMIN_REQUIRED",
                "message": "Only the organization's owner or an admin can add its secrets"})
    same_name = (Secret.org_id == org_id) if org_id else and_(Secret.user_id == current_user.id, Secret.org_id.is_(None))
    existing = await db.execute(select(Secret.id).where(Secret.name == body.name, same_name).limit(1))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "SECRET_NAME_EXISTS", "message": "A secret with this name already exists"},
        )

    secret = Secret(
        user_id=current_user.id,
        org_id=org_id,
        name=body.name,
        description=body.description,
        encrypted_value=encrypt_api_key(body.value),
        browser_domains=body.browser_domains,
    )
    db.add(secret)
    await db.flush()
    await _log(db, current_user, secret, "created", "added")
    await record_audit(db, current_user.id, "secret.created", request, details=secret.name)
    await db.commit()
    await db.refresh(secret)
    logger.info("secret_created user=%s name=%s org=%s", current_user.id, body.name, org_id)

    return {"status": "success", "data": (await _out(db, current_user, [secret]))[0]}


@router.patch("/{secret_id}", summary="Update a secret", response_model=SecretResponse)
async def update_secret(
    secret_id: str,
    body: SecretUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    secret = await _managed_secret(secret_id, current_user, db)

    if body.value is not None:
        secret.encrypted_value = encrypt_api_key(body.value)
    if body.description is not None:
        secret.description = body.description
    if "browser_domains" in body.model_fields_set:
        secret.browser_domains = body.browser_domains

    await _log(db, current_user, secret, "updated", "changed")
    if body.value is not None:
        await record_audit(db, current_user.id, "secret.updated", request, details=secret.name)
    await db.commit()
    await db.refresh(secret)
    logger.info("secret_updated user=%s secret=%s", current_user.id, secret_id)

    return {"status": "success", "data": (await _out(db, current_user, [secret]))[0]}


@router.delete("/{secret_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a secret")
async def delete_secret(
    secret_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    secret = await _managed_secret(secret_id, current_user, db)
    await _log(db, current_user, secret, "deleted", "deleted")
    await record_audit(db, current_user.id, "secret.deleted", request, details=secret.name)
    await db.delete(secret)
    await db.commit()
    logger.info("secret_deleted user=%s secret=%s name=%s", current_user.id, secret_id, secret.name)


@router.patch("/{secret_id}/toggle", summary="Toggle secret active status", response_model=SecretResponse)
async def toggle_secret(
    secret_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    secret = await _managed_secret(secret_id, current_user, db)
    secret.is_active = not secret.is_active
    await _log(db, current_user, secret, "toggled", "turned on" if secret.is_active else "turned off")
    await db.commit()
    await db.refresh(secret)

    return {"status": "success", "data": (await _out(db, current_user, [secret]))[0]}


@router.post("/{secret_id}/make-personal", summary="Move an organization's secret you added back to your own",
             response_model=SecretResponse)
async def make_secret_personal(
    secret_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """For a secret that became the organization's only because it was added
    while the organization was selected (before 2026-10-17): the one who added
    it — as the organization's owner or an admin — takes it back. The
    organization's agents stop using it."""
    secret = await _managed_secret(secret_id, current_user, db)
    if secret.org_id is None or secret.user_id != current_user.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {
            "code": "NOT_YOURS_TO_TAKE", "message": "Only an organization's secret you added can become yours"})
    taken = (await db.execute(select(Secret.id).where(
        Secret.user_id == current_user.id, Secret.org_id.is_(None), Secret.name == secret.name))).scalar_one_or_none()
    if taken:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "SECRET_NAME_EXISTS", "message": "You already have a secret with this name"})
    await _log(db, current_user, secret, "made_personal", "took back as personal")
    secret.org_id = None
    await db.commit()
    await db.refresh(secret)
    logger.info("secret_made_personal user=%s secret=%s", current_user.id, secret_id)
    return {"status": "success", "data": (await _out(db, current_user, [secret]))[0]}
