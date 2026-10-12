import asyncio
import logging
import os
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, status
from sqlalchemy import select, func, and_, or_, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from app.api.deps import get_active_org, get_owned_agent, require_scope, get_single_step_agent
from app.core.database import get_db
from app.core.rate_limit import kb_create_rate_limit, kb_upload_rate_limit
from app.models.agent_knowledge_base import AgentKnowledgeBase
from app.models.kb_document import KBDocument, KBDocumentStatus
from app.models.knowledge_base import KnowledgeBase
from app.models.user import User
from app.schemas.knowledge_base import (
    AgentKBAssign,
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
from app.utils.pagination import decode_cursor, encode_cursor

logger = logging.getLogger(__name__)

router = APIRouter()


def _kb_response(kb: KnowledgeBase) -> dict:
    return {"status": "success", "data": KBOut.model_validate(kb).model_dump()}


async def _get_owned_kb(kb_id: str, user_id: str, db: AsyncSession) -> KnowledgeBase:
    """Fetch a KB owned by the user or their active org."""
    result = await db.execute(
        select(KnowledgeBase).where(
            KnowledgeBase.id == kb_id,
            KnowledgeBase.is_active == True,  # noqa: E712
        )
    )
    kb = result.scalar_one_or_none()
    if not kb or kb.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "KB_NOT_FOUND", "message": "Knowledge base not found"},
        )
    return kb


# ── CRUD ──────────────────────────────────────────────────────


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create knowledge base")
async def create_kb(
    body: KBCreate,
    current_user: User = Depends(require_scope("kb:write")),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(kb_create_rate_limit),
) -> dict:
    # Check tier limits
    limits = KB_TIER_LIMITS.get(current_user.tier, KB_TIER_LIMITS["free"])
    count_result = await db.execute(
        select(func.count()).select_from(KnowledgeBase).where(
            KnowledgeBase.user_id == current_user.id,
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

    # Check for org context
    org_id = None
    org_data = await get_active_org(current_user, db)
    if org_data:
        _, org = org_data
        org_id = org.id

    kb = KnowledgeBase(
        user_id=current_user.id,
        org_id=org_id,
        name=body.name,
        description=body.description,
    )
    db.add(kb)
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
        KnowledgeBase.user_id == current_user.id,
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

    return {
        "status": "success",
        "data": [KBOut.model_validate(kb).model_dump() for kb in kbs],
        "meta": {"total": total, "next_cursor": next_cursor},
    }


@router.get("/{kb_id}", summary="Get knowledge base detail")
async def get_kb(
    kb_id: str,
    current_user: User = Depends(require_scope("kb:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    kb = await _get_owned_kb(kb_id, current_user.id, db)
    return _kb_response(kb)


@router.put("/{kb_id}", summary="Update knowledge base")
async def update_kb(
    kb_id: str,
    body: KBUpdate,
    current_user: User = Depends(require_scope("kb:write")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    kb = await _get_owned_kb(kb_id, current_user.id, db)
    update_data = body.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(kb, key, value)
    await db.commit()
    await db.refresh(kb)
    return _kb_response(kb)


@router.delete("/{kb_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete knowledge base")
async def delete_kb(
    kb_id: str,
    current_user: User = Depends(require_scope("kb:write")),
    db: AsyncSession = Depends(get_db),
) -> None:
    kb = await _get_owned_kb(kb_id, current_user.id, db)

    # Soft delete KB
    kb.is_active = False
    kb.status = "deleted"

    # Delete agent assignments + the KB's chunks/vectors (same transaction;
    # the KB row is soft-deleted, so its FK cascade doesn't fire)
    from app.core.kb import delete_kb_chunks
    await db.execute(delete(AgentKnowledgeBase).where(AgentKnowledgeBase.kb_id == kb_id))
    await delete_kb_chunks(db, kb_id)
    await db.commit()

    # Clean up stored files in background
    async def _cleanup() -> None:
        import shutil
        from pathlib import Path
        from app.config import get_settings

        # Delete stored files
        settings = get_settings()
        kb_dir = Path(settings.UPLOAD_DIR) / current_user.id / "kb" / kb_id
        if kb_dir.exists():
            await asyncio.to_thread(shutil.rmtree, str(kb_dir), True)

    asyncio.create_task(_cleanup())


# ── Documents ─────────────────────────────────────────────────


@router.post("/{kb_id}/documents", status_code=status.HTTP_201_CREATED, summary="Upload document to KB")
async def upload_document(
    kb_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(require_scope("kb:write")),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(kb_upload_rate_limit),
) -> dict:
    kb = await _get_owned_kb(kb_id, current_user.id, db)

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

    # Check storage limits
    limits = KB_TIER_LIMITS.get(current_user.tier, KB_TIER_LIMITS["free"])
    max_bytes = limits["max_storage_mb"] * 1024 * 1024

    total_result = await db.execute(
        select(func.coalesce(func.sum(KnowledgeBase.total_size_bytes), 0)).where(
            KnowledgeBase.user_id == current_user.id,
            KnowledgeBase.is_active == True,  # noqa: E712
        )
    )
    current_storage = total_result.scalar() or 0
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

    dir_path = Path(settings.UPLOAD_DIR) / current_user.id / "kb" / kb_id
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
        logger.exception("upload_document_write_error kb_id=%s user_id=%s", kb_id, current_user.id)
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

    relative_path = f"{current_user.id}/kb/{kb_id}/{storage_name}"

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
    await db.commit()
    await db.refresh(doc)

    # Enqueue Celery task for processing
    from app.workers.tasks import process_kb_document_task
    await asyncio.to_thread(process_kb_document_task.delay, doc.id)

    return {
        "status": "success",
        "data": KBDocumentOut.model_validate(doc).model_dump(),
    }


@router.get("/{kb_id}/documents", summary="List documents in KB")
async def list_documents(
    kb_id: str,
    current_user: User = Depends(require_scope("kb:read")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _get_owned_kb(kb_id, current_user.id, db)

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
    await _get_owned_kb(kb_id, current_user.id, db)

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

    # Validate all KB IDs exist and belong to user
    if body.kb_ids:
        result = await db.execute(
            select(KnowledgeBase.id).where(
                KnowledgeBase.id.in_(body.kb_ids),
                KnowledgeBase.user_id == current_user.id,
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
    await get_single_step_agent(agent_id, current_user.id, db, user=current_user)

    result = await db.execute(
        select(KnowledgeBase)
        .join(AgentKnowledgeBase, AgentKnowledgeBase.kb_id == KnowledgeBase.id)
        .where(
            AgentKnowledgeBase.agent_id == agent_id,
            KnowledgeBase.is_active == True,  # noqa: E712
        )
    )
    kbs = result.scalars().all()

    return {
        "status": "success",
        "data": [KBOut.model_validate(kb).model_dump() for kb in kbs],
    }
