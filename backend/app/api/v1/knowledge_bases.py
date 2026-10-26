import asyncio
import logging
import os
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, status
from sqlalchemy import select, func, and_, or_, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from app.api.deps import get_active_org, require_scope, get_single_step_agent
from app.core import org_scope
from app.core.database import get_db
from app.core.rate_limit import check_rate_limit, kb_create_rate_limit, kb_search_rate_limit
from app.models.agent_knowledge_base import AgentKnowledgeBase
from app.models.kb_document import KBDocument, KBDocumentStatus
from app.models.knowledge_base import KnowledgeBase
from app.models.organization import Organization
from app.models.user import User
from app.schemas.knowledge_base import (
    AgentKBAssign,
    KBSearchRequest,
    ALLOWED_DOCUMENT_EXTENSIONS,
    ALLOWED_DOCUMENT_TYPES,
    DOCUMENT_TYPE_BY_EXTENSION,
    DOCX_TYPE,
    KB_TIER_LIMITS,
    KBCreate,
    KBDocumentOut,
    KBOut,
    KBUpdate,
    LOADED_DOCUMENT_TYPES,
    MAX_DOCUMENT_SIZE_MB,
)
from app.utils.activity import record_activity
from app.utils.pagination import decode_cursor, encode_cursor

logger = logging.getLogger(__name__)

router = APIRouter()


def _kb_out(kb: KnowledgeBase, can_manage: bool, counts: dict | None = None) -> dict:
    return {**KBOut.model_validate(kb).model_dump(), "scope": "org" if kb.org_id else "personal",
            "can_manage": can_manage, **(counts or {})}


def _kb_response(kb: KnowledgeBase, can_manage: bool = True, counts: dict | None = None) -> dict:
    return {"status": "success", "data": _kb_out(kb, can_manage, counts)}


async def _counts(db: AsyncSession, kb_ids: list[str]) -> dict[str, dict]:
    """Per KB: documents still processing, failed ones, and the live agents it
    is attached to — two grouped queries for a whole page."""
    from app.models.agent import Agent
    out = {k: {"documents_processing": 0, "documents_failed": 0, "used_by": 0} for k in kb_ids}
    if not kb_ids:
        return out
    rows = (await db.execute(
        select(KBDocument.kb_id,
               func.count().filter(KBDocument.status.in_([KBDocumentStatus.PENDING, KBDocumentStatus.PROCESSING])),
               func.count().filter(KBDocument.status == KBDocumentStatus.ERROR))
        .where(KBDocument.kb_id.in_(kb_ids)).group_by(KBDocument.kb_id))).all()
    for kb_id, busy, failed in rows:
        out[kb_id].update(documents_processing=busy, documents_failed=failed)
    used = (await db.execute(
        select(AgentKnowledgeBase.kb_id, func.count())
        .join(Agent, Agent.id == AgentKnowledgeBase.agent_id)
        .where(AgentKnowledgeBase.kb_id.in_(kb_ids), Agent.is_active.is_(True))
        .group_by(AgentKnowledgeBase.kb_id))).all()
    for kb_id, n in used:
        out[kb_id]["used_by"] = n
    return out


async def _visible(db: AsyncSession, user: User):
    """KBs the person sees (core/org_scope): their own; and their organization's
    — not a viewer's, who doesn't build agents (docs/ORG_PLAN.md §7.4 C)."""
    return org_scope.visible(KnowledgeBase, user.id, org_scope.seen_org(await get_active_org(user, db)))


async def _managed_orgs(db: AsyncSession, user_id: str, org_ids: set[str]) -> set[str]:
    """Of *org_ids*, those where the person is the owner or an admin."""
    if not org_ids:
        return set()
    from app.models.org_member import OrgMember
    return set((await db.execute(select(OrgMember.org_id).where(
        OrgMember.user_id == user_id, OrgMember.org_id.in_(org_ids),
        OrgMember.role.in_(org_scope.MANAGERS)))).scalars().all())


async def _limits_of(db: AsyncSession, user: User, org_id: str | None) -> tuple[dict, list]:
    """The plan's KB limits and the KBs they count: an organization's KBs go by
    its plan and count together; your own by yours."""
    if org_id:
        tier = (await db.execute(select(Organization.tier).where(Organization.id == org_id))).scalar_one_or_none()
        return KB_TIER_LIMITS.get(tier or "free", KB_TIER_LIMITS["free"]), [KnowledgeBase.org_id == org_id]
    return (KB_TIER_LIMITS.get(user.tier, KB_TIER_LIMITS["free"]),
            [KnowledgeBase.user_id == user.id, KnowledgeBase.org_id.is_(None)])


async def _processing_limit(db: AsyncSession, user: User, kb: KnowledgeBase, kind: str) -> None:
    """Per person per hour, by the plan of the KB's space: new files
    ("uploads") or processing again ("reprocessing"). 429 with Retry-After."""
    from app.core import kb_meter
    space, per_day = await kb_meter.space_and_limit(db, kb)
    if await kb_meter.used_today(space) >= per_day:
        wait = kb_meter.seconds_to_reset()
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, {
            "code": "KB_DAILY_LIMIT",
            "message": f"Today's processing limit for this plan is reached ({per_day:,} passages) — "
                       f"it resets in about {max(round(wait / 3600), 1)} h"}, headers={"Retry-After": str(wait)})
    limits, _ = await _limits_of(db, user, kb.org_id)
    await check_rate_limit(f"rl:kb_{kind}:{user.id}:{kb.org_id or 'personal'}",
                           limit=limits[f"{kind}_per_hour"], window_seconds=3600)


async def _get_kb(kb_id: str, user: User, db: AsyncSession, manage: bool) -> tuple[KnowledgeBase, bool]:
    """A KB the person sees, and whether they may change it; *manage*: they
    must (your own; an organization's: its owner or an admin — core/org_scope)."""
    kb = (await db.execute(select(KnowledgeBase).where(
        KnowledgeBase.id == kb_id, KnowledgeBase.is_active.is_(True), await _visible(db, user)))).scalar_one_or_none()
    if not kb:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "KB_NOT_FOUND", "message": "Knowledge base not found"},
        )
    can = await org_scope.can_manage(db, user.id, kb)
    if manage and not can:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {
            "code": "ORG_ADMIN_REQUIRED",
            "message": "Only the organization's owner or an admin changes its knowledge bases — you can use them in its agents"})
    return kb, can


# ── CRUD ──────────────────────────────────────────────────────



async def _note(db: AsyncSession, kb: KnowledgeBase, user_id: str, event: str, summary: str, **meta) -> None:
    """A change to a knowledge base, on the Activity page of its space."""
    await record_activity(db, org_id=kb.org_id, actor_id=user_id, event_type=event, target_type="knowledge_base",
                          target_id=kb.id, target_name=kb.name, summary=summary, metadata=meta or None)

@router.post("", status_code=status.HTTP_201_CREATED, summary="Create knowledge base")
async def create_kb(
    body: KBCreate,
    current_user: User = Depends(require_scope("kb:write")),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(kb_create_rate_limit),
) -> dict:
    # Yours unless an owner or admin gives it to the organization (never by
    # which organization happens to be selected: docs/ORG_PLAN.md F18).
    org_id = None
    if body.share_with_org:
        org_data = await get_active_org(current_user, db)
        if not org_data or not await org_scope.can_share_with_org(db, current_user.id, org_data[1].id):
            raise HTTPException(status.HTTP_403_FORBIDDEN, {
                "code": "ORG_ADMIN_REQUIRED",
                "message": "Only the organization's owner or an admin adds knowledge bases to it"})
        org_id = org_data[1].id

    # Check tier limits
    limits, counted = await _limits_of(db, current_user, org_id)
    count_result = await db.execute(
        select(func.count()).select_from(KnowledgeBase).where(
            *counted,
            KnowledgeBase.is_active == True,  # noqa: E712
        )
    )
    current_count = count_result.scalar() or 0
    if current_count >= limits["max_kbs"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "KB_LIMIT_REACHED",
                "message": f"Your plan allows up to {limits['max_kbs']} knowledge bases",
            },
        )

    kb = KnowledgeBase(
        user_id=current_user.id,
        org_id=org_id,
        name=body.name,
        description=body.description,
    )
    db.add(kb)
    await db.flush()
    await _note(db, kb, current_user.id, "kb.created", f"created knowledge base {kb.name}")
    await db.commit()
    await db.refresh(kb)
    return _kb_response(kb)


_KB_SORT_COLUMNS = {
    "created_at": KnowledgeBase.created_at,
    "name": KnowledgeBase.name,
    "total_documents": KnowledgeBase.total_documents,
    "total_size_bytes": KnowledgeBase.total_size_bytes,
}


@router.get("", summary="List knowledge bases")
async def list_kbs(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=200),
    sort: str = Query(default="created_at", pattern="^(created_at|name|total_documents|total_size_bytes)$"),
    order: str = Query(default="desc", pattern="^(asc|desc)$"),
    has_documents: bool | None = Query(default=None),
    current_user: User = Depends(require_scope("kb:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    base_filter = [
        await _visible(db, current_user),
        KnowledgeBase.is_active == True,  # noqa: E712
    ]

    if search:
        from app.utils.query_helpers import escape_like
        pattern = f"%{escape_like(search)}%"
        base_filter.append(or_(KnowledgeBase.name.ilike(pattern), KnowledgeBase.description.ilike(pattern)))

    if has_documents is True:
        base_filter.append(KnowledgeBase.total_documents > 0)
    elif has_documents is False:
        base_filter.append(KnowledgeBase.total_documents == 0)

    # Sort
    sort_col = _KB_SORT_COLUMNS.get(sort, KnowledgeBase.created_at)
    order_col = sort_col.desc() if order == "desc" else sort_col.asc()

    query = (
        select(KnowledgeBase)
        .where(*base_filter)
        .order_by(order_col, KnowledgeBase.id.desc())
        .limit(limit + 1)
    )

    if cursor:
        cursor_dt, cursor_id = decode_cursor(cursor)
        query = query.where(
            (KnowledgeBase.created_at < cursor_dt)
            | (and_(KnowledgeBase.created_at == cursor_dt, KnowledgeBase.id < cursor_id))
        )

    result = await db.execute(query)
    kbs = list(result.scalars().all())

    has_more = len(kbs) > limit
    if has_more:
        kbs = kbs[:limit]

    next_cursor = encode_cursor(kbs[-1].created_at, kbs[-1].id) if has_more else None

    # Get total count
    total_result = await db.execute(
        select(func.count()).select_from(KnowledgeBase).where(*base_filter)
    )
    total = total_result.scalar() or 0

    managed = await _managed_orgs(db, current_user.id, {kb.org_id for kb in kbs if kb.org_id})
    counts = await _counts(db, [kb.id for kb in kbs])
    return {
        "status": "success",
        "data": [_kb_out(kb, kb.org_id in managed if kb.org_id else kb.user_id == current_user.id, counts[kb.id])
                 for kb in kbs],
        "meta": {"total": total, "next_cursor": next_cursor},
    }


@router.get("/{kb_id}", summary="Get knowledge base detail")
async def get_kb(
    kb_id: str,
    current_user: User = Depends(require_scope("kb:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    kb, can = await _get_kb(kb_id, current_user, db, manage=False)
    return _kb_response(kb, can, (await _counts(db, [kb.id]))[kb.id])


@router.put("/{kb_id}", summary="Update knowledge base")
async def update_kb(
    kb_id: str,
    body: KBUpdate,
    current_user: User = Depends(require_scope("kb:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    kb, _ = await _get_kb(kb_id, current_user, db, manage=True)
    update_data = body.model_dump(exclude_unset=True)
    before = kb.name
    changed = sorted(k for k, v in update_data.items() if getattr(kb, k) != v)
    for key, value in update_data.items():
        setattr(kb, key, value)
    if changed:
        await _note(db, kb, current_user.id, "kb.updated",
                    f"renamed knowledge base {before} to {kb.name}" if kb.name != before
                    else f"edited knowledge base {kb.name}", changed=changed, **({"from": before} if kb.name != before else {}))
    await db.commit()
    await db.refresh(kb)
    return _kb_response(kb, True, (await _counts(db, [kb.id]))[kb.id])


async def _agents_using(db: AsyncSession, kb_id: str, extra=None, limit: int = 500) -> list:
    """The live agents a KB is attached to (agent_knowledge_bases, indexed by kb_id)."""
    from app.models.agent import Agent
    query = (select(Agent).join(AgentKnowledgeBase, AgentKnowledgeBase.agent_id == Agent.id)
             .where(AgentKnowledgeBase.kb_id == kb_id, Agent.is_active.is_(True)))
    if extra is not None:
        query = query.where(extra)
    return list((await db.execute(query.order_by(Agent.name).limit(limit))).scalars())


async def _tell_agent_managers(db: AsyncSession, agents: list, actor_id: str, kb_name: str) -> None:
    """Each agent's managers (not who deleted it) hear it lost the knowledge base."""
    from html import escape

    from app.core.agent_access import managers_of_many
    from app.models.notification import Notification
    managers = await managers_of_many(db, agents)
    for agent in agents:
        for user_id in managers.get(agent.id, []):
            if user_id == actor_id:
                continue
            db.add(Notification(
                user_id=user_id, agent_id=agent.id, event="kb_removed",
                title=f"Knowledge base “{escape(kb_name[:80])}” was deleted"[:200],
                body=(f"{escape(agent.name[:80])} no longer reads it. Attach another one from the agent's "
                      "Knowledge tab if it still needs one.")[:500]))


@router.delete("/{kb_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete knowledge base")
async def delete_kb(
    kb_id: str,
    detach: bool = Query(False, description="Take it off the agents that use it first"),
    current_user: User = Depends(require_scope("kb:write")),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Agents that use it would lose it without a word: refused (409, which
    agents) unless ``detach`` takes it off them first and tells their
    managers (docs/KNOWLEDGE_BASES_UI_PLAN.md Q2)."""
    kb, _ = await _get_kb(kb_id, current_user, db, manage=True)

    agents = await _agents_using(db, kb_id)
    if agents and not detach:
        from app.core.agent_access import accessible_agents
        seen = await _agents_using(db, kb_id, extra=accessible_agents(current_user.id), limit=20)
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "KB_IN_USE", "agents": len(agents), "names": [a.name for a in seen],
            "message": f"{len(agents)} agent{'s use' if len(agents) > 1 else ' uses'} this knowledge base. "
                       "Deleting it can take it off those agents first"})
    if agents:
        await _tell_agent_managers(db, agents, current_user.id, kb.name)

    # Soft delete KB
    kb.is_active = False
    kb.status = "deleted"

    # Delete agent assignments + the KB's chunks/vectors (same transaction;
    # the KB row is soft-deleted, so its FK cascade doesn't fire)
    from app.core.kb import delete_kb_chunks
    await db.execute(delete(AgentKnowledgeBase).where(AgentKnowledgeBase.kb_id == kb_id))
    await delete_kb_chunks(db, kb_id)
    await _note(db, kb, current_user.id, "kb.deleted", f"deleted knowledge base {kb.name}",
                **({"agents": len(agents)} if agents else {}))
    await db.commit()

    # Clean up stored files in background
    async def _cleanup() -> None:
        import shutil
        from pathlib import Path
        from app.config import get_settings

        # Delete stored files
        settings = get_settings()
        kb_dir = Path(settings.UPLOAD_DIR) / owner_dir / "kb" / kb_id
        if kb_dir.exists():
            await asyncio.to_thread(shutil.rmtree, str(kb_dir), True)

    owner_dir = kb.user_id  # its files are kept under whoever made it, whoever deletes it
    asyncio.create_task(_cleanup())


@router.post("/{kb_id}/make-personal", summary="Move an organization's KB you made back to your own")
async def make_kb_personal(
    kb_id: str,
    current_user: User = Depends(require_scope("kb:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """For a KB that became the organization's only because it was made while
    the organization was selected (before 2026-10-18): the one who made it — as
    its owner or an admin — takes it back. The organization's agents stop using
    it (it is taken off them); their own personal agents can have it again."""
    kb, _ = await _get_kb(kb_id, current_user, db, manage=True)
    if kb.org_id is None or kb.user_id != current_user.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {
            "code": "NOT_YOURS_TO_TAKE", "message": "Only an organization's knowledge base you made can become yours"})
    from app.models.agent import Agent
    taken_off = (await db.execute(delete(AgentKnowledgeBase).where(
        AgentKnowledgeBase.kb_id == kb.id,
        AgentKnowledgeBase.agent_id.in_(select(Agent.id).where(Agent.org_id.is_not(None))),
    ).returning(AgentKnowledgeBase.agent_id))).scalars().all()
    await _note(db, kb, current_user.id, "kb.made_personal", f"took knowledge base {kb.name} out of the organization",
                **({"agents": len(taken_off)} if taken_off else {}))
    kb.org_id = None
    await db.commit()
    await db.refresh(kb)
    logger.info("kb_made_personal user=%s kb=%s taken_off=%d", current_user.id, kb_id, len(taken_off))
    return _kb_response(kb, True, (await _counts(db, [kb.id]))[kb.id])


# ── Documents ─────────────────────────────────────────────────


async def _save_upload(kb: KnowledgeBase, file: UploadFile, user: User, db: AsyncSession,
                       replacing_bytes: int = 0) -> tuple[str, str, str, int]:
    """Check and store an uploaded file for *kb*: (stored path, its safe
    name, its type, its size). *replacing_bytes*: the size of the file it
    replaces (it frees that much of the plan's storage). Raises HTTPException."""
    # Validate MIME type. Word / HTML: the extension decides (browsers send an
    # empty or generic type for .docx; a .docx sent as text would be read as text).
    filename = file.filename or "upload"
    _, ext = os.path.splitext(filename)
    content_type = file.content_type or "application/octet-stream"
    if ext.lower() in DOCUMENT_TYPE_BY_EXTENSION:
        content_type = DOCUMENT_TYPE_BY_EXTENSION[ext.lower()]
    elif content_type in LOADED_DOCUMENT_TYPES:
        content_type = "application/octet-stream"  # e.g. a .txt declared as HTML
    if content_type not in ALLOWED_DOCUMENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_FILE_TYPE",
                "message": f"Allowed types: {', '.join(sorted(ALLOWED_DOCUMENT_TYPES))}",
            },
        )

    # Validate extension
    if ext.lower() not in ALLOWED_DOCUMENT_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_FILE_EXTENSION",
                "message": f"Allowed extensions: {', '.join(sorted(ALLOWED_DOCUMENT_EXTENSIONS))}",
            },
        )

    # Check storage limits (an organization's KBs: its plan, all of them together)
    limits, counted = await _limits_of(db, user, kb.org_id)
    max_bytes = limits["max_storage_mb"] * 1024 * 1024

    total_result = await db.execute(
        select(func.coalesce(func.sum(KnowledgeBase.total_size_bytes), 0)).where(
            *counted,
            KnowledgeBase.is_active == True,  # noqa: E712
        )
    )
    current_storage = (total_result.scalar() or 0) - replacing_bytes
    # We'll check after reading the file

    # Stream file to disk
    from pathlib import Path
    import aiofiles
    from app.config import get_settings
    from app.utils.storage import sanitize_filename

    settings = get_settings()
    safe_name = sanitize_filename(filename)
    file_id = uuid.uuid4().hex[:12]
    storage_name = f"{file_id}_{safe_name}"

    dir_path = Path(settings.UPLOAD_DIR) / kb.user_id / "kb" / kb.id  # one place per KB, whoever adds to it
    await asyncio.to_thread(dir_path.mkdir, parents=True, exist_ok=True)
    file_path = dir_path / storage_name

    max_file_bytes = MAX_DOCUMENT_SIZE_MB * 1024 * 1024
    total_size = 0
    chunk_size = 64 * 1024

    try:
        async with aiofiles.open(file_path, "wb") as f:
            while chunk := await file.read(chunk_size):
                # A .docx is a zip archive.
                if total_size == 0 and content_type == DOCX_TYPE and not chunk.startswith(b"PK\x03\x04"):
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail={"code": "INVALID_FILE_CONTENT", "message": "This file is not a Word (.docx) document"},
                    )
                total_size += len(chunk)
                if total_size > max_file_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail={
                            "code": "FILE_TOO_LARGE",
                            "message": f"File exceeds {MAX_DOCUMENT_SIZE_MB}MB limit",
                        },
                    )
                await f.write(chunk)
    except HTTPException:
        await asyncio.to_thread(file_path.unlink, missing_ok=True)
        raise
    except Exception:
        logger.exception("upload_document_write_error kb_id=%s user_id=%s", kb.id, user.id)
        await asyncio.to_thread(file_path.unlink, missing_ok=True)
        raise

    if total_size == 0:
        await asyncio.to_thread(file_path.unlink, missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "EMPTY_FILE", "message": "Empty files are not allowed"},
        )

    # Check total storage after reading file size
    if current_storage + total_size > max_bytes:
        await asyncio.to_thread(file_path.unlink, missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "STORAGE_LIMIT_REACHED",
                "message": f"Your plan allows up to {limits['max_storage_mb']}MB total storage",
            },
        )

    return f"{kb.user_id}/kb/{kb.id}/{storage_name}", safe_name, content_type, total_size


@router.post("/{kb_id}/documents", status_code=status.HTTP_201_CREATED, summary="Upload document to KB")
async def upload_document(
    kb_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(require_scope("kb:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    kb, _ = await _get_kb(kb_id, current_user, db, manage=True)
    await _processing_limit(db, current_user, kb, "uploads")
    relative_path, safe_name, content_type, total_size = await _save_upload(kb, file, current_user, db)

    doc = KBDocument(
        kb_id=kb_id,
        user_id=current_user.id,
        filename=safe_name,
        content_type=content_type,
        size_bytes=total_size,
        storage_path=relative_path,
        status=KBDocumentStatus.PENDING,
    )
    db.add(doc)
    await db.flush()
    await _note(db, kb, current_user.id, "kb.document_added", f"added {safe_name} to {kb.name}",
                filename=safe_name, document_id=doc.id)
    await db.commit()
    await db.refresh(doc)

    # Enqueue Celery task for processing
    from app.workers.tasks import process_kb_document_task
    await asyncio.to_thread(process_kb_document_task.delay, doc.id)

    return {
        "status": "success",
        "data": KBDocumentOut.model_validate(doc).model_dump(),
    }


def _stored_file(storage_path: str):
    """A document's file on disk, if it is still there (inside the uploads folder)."""
    from app.utils.storage import resolve_path
    try:
        path = resolve_path(storage_path)
    except (TypeError, ValueError):
        return None
    return path if path.is_file() else None


async def _document(db: AsyncSession, kb_id: str, doc_id: str, lock: bool = False) -> KBDocument:
    query = select(KBDocument).where(KBDocument.id == doc_id, KBDocument.kb_id == kb_id)
    doc = (await db.execute(query.with_for_update() if lock else query)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "DOCUMENT_NOT_FOUND", "message": "Document not found"})
    return doc


async def _leave_ready(db: AsyncSession, doc: KBDocument) -> None:
    """A ready document going back to processing no longer counts (the worker
    counts it again when it is ready)."""
    if doc.status == KBDocumentStatus.READY:
        from sqlalchemy import update as sa_update
        await db.execute(sa_update(KnowledgeBase).where(KnowledgeBase.id == doc.kb_id).values(
            total_documents=func.greatest(KnowledgeBase.total_documents - 1, 0),
            total_size_bytes=func.greatest(KnowledgeBase.total_size_bytes - doc.size_bytes, 0)))


def _busy(doc: KBDocument) -> HTTPException | None:
    """Refused while a worker has it — not when one was killed and left it
    stuck (KBDocumentStatus.STALE_AFTER_SECONDS)."""
    if doc.status in KBDocumentStatus.ACTIVE and not KBDocumentStatus.stuck(doc.status, doc.status_at):
        return HTTPException(status.HTTP_409_CONFLICT, {
            "code": "DOCUMENT_BUSY", "message": "It is being processed — wait until it is done"})
    return None


@router.post("/{kb_id}/documents/{doc_id}/reprocess", summary="Process a document again")
async def reprocess_document(
    kb_id: str,
    doc_id: str,
    current_user: User = Depends(require_scope("kb:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Read, split and embed it again from its stored file (a failure that
    may not happen again, a better reader since). Its file must still be
    there — otherwise upload it again (PUT)."""
    kb, _ = await _get_kb(kb_id, current_user, db, manage=True)
    doc = await _document(db, kb_id, doc_id, lock=True)
    if busy := _busy(doc):
        raise busy
    if await asyncio.to_thread(_stored_file, doc.storage_path) is None:
        raise HTTPException(status.HTTP_409_CONFLICT, {
            "code": "FILE_MISSING", "message": "Its file is gone — upload it again"})
    await _processing_limit(db, current_user, kb, "reprocessing")
    await _leave_ready(db, doc)
    doc.status, doc.error_message, doc.status_at = KBDocumentStatus.PENDING, None, func.now()
    await db.commit()
    await db.refresh(doc)
    from app.workers.tasks import process_kb_document_task
    await asyncio.to_thread(process_kb_document_task.delay, doc.id)
    return {"status": "success", "data": KBDocumentOut.model_validate(doc).model_dump()}


@router.put("/{kb_id}/documents/{doc_id}", summary="Replace a document's file")
async def replace_document(
    kb_id: str,
    doc_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(require_scope("kb:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """A new file for the same document (Q5): sources cited from it still
    point at it. Its passages stay searchable until the new ones are ready
    (the worker swaps them in one transaction); if the new file fails, it has
    none."""
    kb, _ = await _get_kb(kb_id, current_user, db, manage=True)
    doc = await _document(db, kb_id, doc_id)
    if busy := _busy(doc):
        raise busy
    await _processing_limit(db, current_user, kb, "reprocessing")
    counted = doc.size_bytes if doc.status == KBDocumentStatus.READY else 0
    relative_path, safe_name, content_type, size = await _save_upload(kb, file, current_user, db, counted)
    # No row lock while the file streams in; checked again under one.
    await db.refresh(doc, with_for_update=True)
    if (busy := _busy(doc)) or (doc.status == KBDocumentStatus.READY) != bool(counted):
        new = await asyncio.to_thread(_stored_file, relative_path)
        if new is not None:
            await asyncio.to_thread(new.unlink, True)
        raise busy or HTTPException(status.HTTP_409_CONFLICT, {
            "code": "DOCUMENT_BUSY", "message": "It changed while uploading — try again"})
    old_path, old_name = doc.storage_path, doc.filename
    await _leave_ready(db, doc)
    doc.storage_path, doc.filename, doc.content_type, doc.size_bytes = relative_path, safe_name, content_type, size
    doc.status, doc.error_message, doc.status_at = KBDocumentStatus.PENDING, None, func.now()
    await _note(db, kb, current_user.id, "kb.document_replaced", f"replaced {old_name} in {kb.name} with {safe_name}",
                filename=safe_name, document_id=doc.id, **({"from": old_name} if old_name != safe_name else {}))
    await db.commit()
    await db.refresh(doc)
    old = await asyncio.to_thread(_stored_file, old_path)
    if old is not None:
        await asyncio.to_thread(old.unlink, True)
    from app.workers.tasks import process_kb_document_task
    await asyncio.to_thread(process_kb_document_task.delay, doc.id)
    return {"status": "success", "data": KBDocumentOut.model_validate(doc).model_dump()}


@router.get("/{kb_id}/documents/{doc_id}/chunks", summary="A document's passages")
async def document_chunks(
    kb_id: str,
    doc_id: str,
    offset: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=50, ge=1, le=100),
    q: str | None = Query(default=None, max_length=200, description="Only passages containing this text"),
    current_user: User = Depends(require_scope("kb:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """What a document became: its passages in order, each with the context
    written for it (contextual retrieval), and the embedding model used."""
    from app.models.kb_chunk import KBChunk
    from app.utils.query_helpers import escape_like
    await _get_kb(kb_id, current_user, db, manage=False)
    doc = await _document(db, kb_id, doc_id)
    where = [KBChunk.doc_id == doc.id]
    if q:
        where.append(KBChunk.content.ilike(f"%{escape_like(q)}%"))
    total = (await db.execute(select(func.count()).select_from(KBChunk).where(*where))).scalar_one()
    rows = (await db.execute(
        select(KBChunk.chunk_index, KBChunk.content, KBChunk.context).where(*where)
        .order_by(KBChunk.chunk_index).offset(offset).limit(limit))).all()
    models = list((await db.execute(select(KBChunk.embedding_model).where(KBChunk.doc_id == doc.id)
                                   .distinct().limit(5))).scalars())
    contextual = (await db.execute(select(func.count()).select_from(KBChunk).where(
        KBChunk.doc_id == doc.id, KBChunk.context.is_not(None)))).scalar_one()
    return {"status": "success", "data": {
        "document": KBDocumentOut.model_validate(doc).model_dump(),
        "embedding_models": models, "with_context": contextual, "total": total,
        "items": [{"index": r.chunk_index, "content": r.content[:4000], "context": r.context} for r in rows],
    }}


@router.post("/{kb_id}/search", summary="Try a search: the passages an agent would get")
async def search_kb(
    kb_id: str,
    body: KBSearchRequest,
    current_user: User = Depends(require_scope("kb:read")),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(kb_search_rate_limit),
) -> dict:
    """The knowledge base's retrieval as an agent searching it gets it —
    hybrid search, rerank, the relevance cutoff — and what the cutoff left
    out. No answer is written (Q3); whoever may use the KB may try it (Q4)."""
    from app.core import embeddings, kb as kb_core
    await _get_kb(kb_id, current_user, db, manage=False)
    query = body.query.strip()
    try:
        vector = await embeddings.embed_query(query)
    except Exception as exc:
        logger.warning("kb_search_embed_failed kb=%s err=%s", kb_id, type(exc).__name__)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, {
            "code": "SEARCH_UNAVAILABLE", "message": "Search is unavailable right now — try again in a minute"}) from exc
    stats: dict = {}
    rejected: list = []
    hits = await kb_core.recall_kb(db, [kb_id], query, vector, n=body.top_k, origin="try", stats=stats,
                                   rejected=rejected)

    def out(c) -> dict:
        m = c.metadata
        return {"doc_id": m.get("doc_id"), "filename": m.get("filename"), "index": m.get("chunk_index"),
                "content": c.content[:2000], "context": m.get("context"), "relevance": m.get("relevance"),
                "distance": round(c.distance, 4), "keyword_hit": m.get("keyword_hit"), "named": m.get("named")}
    return {"status": "success", "data": {
        "query": query, "results": [out(c) for c in hits], "left_out": [out(c) for c in rejected[:10]],
        "candidates": stats.get("candidates", 0), "rerank": stats.get("rerank"), "latency_ms": stats.get("latency_ms"),
    }}


@router.get("/{kb_id}/agents", summary="Agents that use a knowledge base")
async def kb_agents(
    kb_id: str,
    current_user: User = Depends(require_scope("kb:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """By name only the agents the person may use; the rest are a count."""
    from app.core.agent_access import accessible_agents
    await _get_kb(kb_id, current_user, db, manage=False)
    everyone = await _agents_using(db, kb_id)
    seen = await _agents_using(db, kb_id, extra=accessible_agents(current_user.id))
    return {"status": "success", "data": {
        "agents": [{"id": a.id, "name": a.name} for a in seen], "others": len(everyone) - len(seen)}}


@router.get("/{kb_id}/documents", summary="List documents in KB")
async def list_documents(
    kb_id: str,
    current_user: User = Depends(require_scope("kb:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _get_kb(kb_id, current_user, db, manage=False)

    result = await db.execute(
        select(KBDocument)
        .options(defer(KBDocument.storage_path))
        .where(KBDocument.kb_id == kb_id)
        .order_by(KBDocument.created_at.desc())
        .limit(200)
    )
    docs = result.scalars().all()

    return {
        "status": "success",
        "data": [KBDocumentOut.model_validate(d).model_dump() for d in docs],
    }


@router.delete(
    "/{kb_id}/documents/{doc_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete document from KB",
)
async def delete_document(
    kb_id: str,
    doc_id: str,
    current_user: User = Depends(require_scope("kb:write")),
    db: AsyncSession = Depends(get_db),
) -> None:
    kb, _ = await _get_kb(kb_id, current_user, db, manage=True)

    result = await db.execute(
        select(KBDocument).where(KBDocument.id == doc_id, KBDocument.kb_id == kb_id)
    )
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DOCUMENT_NOT_FOUND", "message": "Document not found"},
        )

    # Update KB totals
    if doc.status == KBDocumentStatus.READY:
        from sqlalchemy import update as sa_update
        await db.execute(
            sa_update(KnowledgeBase)
            .where(KnowledgeBase.id == kb_id)
            .values(
                total_documents=func.greatest(KnowledgeBase.total_documents - 1, 0),
                total_size_bytes=func.greatest(KnowledgeBase.total_size_bytes - doc.size_bytes, 0),
            )
        )

    await db.delete(doc)
    await _note(db, kb, current_user.id, "kb.document_removed", f"removed {doc.filename} from {kb.name}",
                filename=doc.filename)
    await db.commit()

    # Chunks/vectors went with the document row (FK ON DELETE CASCADE).
    # Clean up the stored file in background.
    async def _cleanup() -> None:
        from app.utils.storage import resolve_path

        try:
            full_path = resolve_path(doc.storage_path)
            await asyncio.to_thread(full_path.unlink, missing_ok=True)
        except Exception as exc:
            logger.warning("Failed to delete file %s: %s", doc.storage_path, exc)

    asyncio.create_task(_cleanup())


# ── Agent KB assignment ───────────────────────────────────────


agent_kb_router = APIRouter()


@agent_kb_router.put(
    "/{agent_id}/knowledge-bases",
    summary="Assign knowledge bases to agent",
)
async def assign_kbs(
    agent_id: str,
    body: AgentKBAssign,
    current_user: User = Depends(require_scope("kb:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await get_single_step_agent(agent_id, current_user.id, db, user=current_user)

    # Only KBs its runs may use (core/org_scope): an organization's agent, its
    # organization's; a personal agent, its owner's own — never someone's
    # personal KB in an agent others run (docs/ORG_PLAN.md F18).
    if body.kb_ids:
        result = await db.execute(
            select(KnowledgeBase.id).where(
                KnowledgeBase.id.in_(body.kb_ids),
                org_scope.usable(KnowledgeBase, org_scope.Scope.of_run(agent.user_id, agent.org_id)),
                KnowledgeBase.is_active == True,  # noqa: E712
            )
        )
        valid_ids = {row[0] for row in result.all()}
        invalid = [kid for kid in body.kb_ids if kid not in valid_ids]
        if invalid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"code": "INVALID_KB_IDS", "message": f"Knowledge bases not found: {', '.join(invalid)}"},
            )

    # Replace all assignments: delete existing, add new
    await db.execute(delete(AgentKnowledgeBase).where(AgentKnowledgeBase.agent_id == agent_id))

    for kb_id in body.kb_ids:
        db.add(AgentKnowledgeBase(agent_id=agent_id, kb_id=kb_id))

    await db.commit()

    # Return current assignments
    result = await db.execute(
        select(KnowledgeBase)
        .join(AgentKnowledgeBase, AgentKnowledgeBase.kb_id == KnowledgeBase.id)
        .where(AgentKnowledgeBase.agent_id == agent_id)
    )
    kbs = result.scalars().all()

    return {
        "status": "success",
        "data": [KBOut.model_validate(kb).model_dump() for kb in kbs],
    }


@agent_kb_router.get(
    "/{agent_id}/knowledge-bases",
    summary="List agent's knowledge bases",
)
async def list_agent_kbs(
    agent_id: str,
    current_user: User = Depends(require_scope("kb:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = await get_single_step_agent(agent_id, current_user.id, db, user=current_user)

    result = await db.execute(
        select(KnowledgeBase)
        .join(AgentKnowledgeBase, AgentKnowledgeBase.kb_id == KnowledgeBase.id)
        .where(
            AgentKnowledgeBase.agent_id == agent_id,
            KnowledgeBase.is_active == True,  # noqa: E712
        )
    )
    kbs = result.scalars().all()
    # Attached before KBs went by the agent's scope, but of another: not read by its runs.
    in_use = set((await db.execute(org_scope.usable_kbs_of(agent))).scalars().all())

    managed = await _managed_orgs(db, current_user.id, {kb.org_id for kb in kbs if kb.org_id})
    counts = await _counts(db, [kb.id for kb in kbs])
    return {
        "status": "success",
        "data": [{**_kb_out(kb, kb.org_id in managed if kb.org_id else kb.user_id == current_user.id, counts[kb.id]),
                  "in_use": kb.id in in_use} for kb in kbs],
    }
