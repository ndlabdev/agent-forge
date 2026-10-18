"""File serving endpoint for run attachments.

Local backend: serves files directly from disk.
S3 backend: redirects to a presigned download URL.
"""

import logging
import mimetypes
import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Path as PathParam, status
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.config import get_settings
from app.core.database import get_db
from app.core.run_access import visible_runs
from app.models.run import Run
from app.models.user import User
from app.utils.storage import generate_download_url, get_storage, LocalStorageBackend

logger = logging.getLogger(__name__)

router = APIRouter()

_SAFE_FILENAME_RE = re.compile(r"^[a-zA-Z0-9._-]+$")


@router.get(
    "/{run_id}/{filename}",
    summary="Download a run attachment",
    response_model=None,
)
async def get_file(
    run_id: str,
    filename: str = PathParam(..., max_length=150),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FileResponse | RedirectResponse:
    # Reject filenames with unsafe characters early
    if not _SAFE_FILENAME_RE.match(filename):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_PATH", "message": "Invalid file path"},
        )

    # A run they see (core/run_access): their own, or on an agent they manage
    result = await db.execute(
        select(Run.user_id).where(
            and_(Run.id == run_id, visible_runs(current_user.id))
        )
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FILE_NOT_FOUND", "message": "File not found"},
        )

    relative_path = f"{current_user.id}/{run_id}/{filename}"
    backend = get_storage()

    # S3 backend: redirect to presigned URL
    if not isinstance(backend, LocalStorageBackend):
        url = await generate_download_url(relative_path, filename)
        if url:
            return RedirectResponse(url=url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FILE_NOT_FOUND", "message": "File not found"},
        )

    # Local backend: serve from disk
    settings = get_settings()
    file_path = Path(settings.UPLOAD_DIR) / current_user.id / run_id / filename

    # Prevent path traversal
    try:
        file_path.resolve().relative_to(Path(settings.UPLOAD_DIR).resolve())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_PATH", "message": "Invalid file path"},
        )

    if not file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FILE_NOT_FOUND", "message": "File not found"},
        )

    media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"

    return FileResponse(
        path=file_path,
        filename=filename,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
