"""File serving endpoint for run attachments.

Files are served to the frontend as downloads. The UUID-prefixed filename
makes URLs unguessable. Auth is required to prevent enumeration.
"""

import logging
import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Path as PathParam, status
from fastapi.responses import FileResponse
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.config import get_settings
from app.core.database import get_db
from app.models.run import Run
from app.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter()

_SAFE_FILENAME_RE = re.compile(r"^[a-zA-Z0-9._-]+$")


@router.get(
    "/{run_id}/{filename}",
    summary="Download a run attachment",
)
async def get_file(
    run_id: str,
    filename: str = PathParam(..., max_length=150),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    # Reject filenames with unsafe characters early
    if not _SAFE_FILENAME_RE.match(filename):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_PATH", "message": "Invalid file path"},
        )

    # Verify user owns this run
    result = await db.execute(
        select(Run.user_id).where(
            and_(Run.id == run_id, Run.user_id == current_user.id)
        )
    )
    if not result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FILE_NOT_FOUND", "message": "File not found"},
        )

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

    import mimetypes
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
