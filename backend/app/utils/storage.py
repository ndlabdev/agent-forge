"""File storage utility for run attachments.

Files are stored on disk at UPLOAD_DIR/{user_id}/{sub_dir}/{uuid}_{filename}.
The engine reads files directly from disk — no HTTP round-trip needed.
"""

import asyncio
import os
import re
import shutil
import uuid
from pathlib import Path
from typing import Any

import aiofiles
from fastapi import UploadFile

from app.config import get_settings

_FILENAME_RE = re.compile(r"[^a-zA-Z0-9._-]")
_MAX_FILENAME_LEN = 100

# Extension allowlist — secondary validation alongside MIME type
_ALLOWED_EXTENSIONS = frozenset({
    ".pdf", ".txt", ".csv", ".md",
    ".png", ".jpg", ".jpeg", ".webp",
})


def sanitize_filename(name: str) -> str:
    """Sanitize filename: strip path separators, replace unsafe chars, limit length."""
    name = os.path.basename(name)
    name = _FILENAME_RE.sub("_", name)
    if len(name) > _MAX_FILENAME_LEN:
        stem, _, ext = name.rpartition(".")
        name = f"{stem[:_MAX_FILENAME_LEN - len(ext) - 1]}.{ext}" if ext else name[:_MAX_FILENAME_LEN]
    return name or "file"


async def _save_file_to_disk(
    user_id: str,
    sub_dir: str,
    file: UploadFile,
) -> dict[str, Any]:
    """Core upload logic: validate, stream to disk, return metadata.

    Raises:
        ValueError: If file type is not allowed or file exceeds size limit.
    """
    settings = get_settings()
    max_bytes = settings.UPLOAD_MAX_FILE_SIZE_MB * 1024 * 1024

    # Validate MIME type (client-supplied — first layer)
    content_type = file.content_type or "application/octet-stream"
    if content_type not in settings.UPLOAD_ALLOWED_TYPES:
        raise ValueError(
            f"File type '{content_type}' is not allowed. "
            f"Allowed: {', '.join(settings.UPLOAD_ALLOWED_TYPES)}"
        )

    safe_name = sanitize_filename(file.filename or "upload")

    # Validate file extension (second layer — prevents MIME spoofing)
    _, ext = os.path.splitext(safe_name)
    if ext.lower() not in _ALLOWED_EXTENSIONS:
        raise ValueError(
            f"File extension '{ext}' is not allowed. "
            f"Allowed: {', '.join(sorted(_ALLOWED_EXTENSIONS))}"
        )

    file_id = uuid.uuid4().hex[:12]
    storage_name = f"{file_id}_{safe_name}"

    dir_path = Path(settings.UPLOAD_DIR) / user_id / sub_dir
    await asyncio.to_thread(dir_path.mkdir, parents=True, exist_ok=True)
    file_path = dir_path / storage_name

    # Stream to disk with size check (non-blocking I/O)
    total_size = 0
    chunk_size = 64 * 1024  # 64KB chunks
    try:
        async with aiofiles.open(file_path, "wb") as f:
            while chunk := await file.read(chunk_size):
                total_size += len(chunk)
                if total_size > max_bytes:
                    raise ValueError(
                        f"File '{safe_name}' exceeds {settings.UPLOAD_MAX_FILE_SIZE_MB}MB limit"
                    )
                await f.write(chunk)
    except Exception:
        # Clean up partial file on any error (size limit, disk full, permission denied)
        await asyncio.to_thread(file_path.unlink, missing_ok=True)
        raise

    if total_size == 0:
        await asyncio.to_thread(file_path.unlink, missing_ok=True)
        raise ValueError("Empty file uploads are not allowed")

    # Store relative path to avoid leaking absolute filesystem paths in DB
    relative_path = f"{user_id}/{sub_dir}/{storage_name}"
    return {
        "id": file_id,
        "filename": safe_name,
        "content_type": content_type,
        "size": total_size,
        "storage_path": relative_path,
        "source": "upload",
    }


async def save_upload(
    user_id: str,
    run_id: str,
    file: UploadFile,
) -> dict[str, Any]:
    """Save an uploaded file for a run. Returns attachment metadata dict."""
    return await _save_file_to_disk(user_id, run_id, file)


async def save_ab_test_upload(
    user_id: str,
    test_id: str,
    task_index: int,
    file: UploadFile,
) -> dict[str, Any]:
    """Save an uploaded file for an A/B test task. Returns attachment metadata dict.

    Files are stored at UPLOAD_DIR/{user_id}/ab_{test_id}/task_{task_index}/{uuid}_{filename}.
    Multiple variants share the same physical files — no duplication.
    """
    return await _save_file_to_disk(user_id, f"ab_{test_id}/task_{task_index}", file)


def delete_ab_test_files(user_id: str, test_id: str) -> None:
    """Delete all uploaded files for an A/B test."""
    upload_dir = Path(get_settings().UPLOAD_DIR).resolve()
    dir_path = (upload_dir / user_id / f"ab_{test_id}").resolve()
    if not dir_path.is_relative_to(upload_dir):
        return
    if dir_path.exists():
        shutil.rmtree(dir_path, ignore_errors=True)


def resolve_path(relative_path: str) -> Path:
    """Resolve a relative storage path to an absolute path.

    Raises:
        ValueError: If the resolved path escapes the upload directory.
    """
    upload_dir = Path(get_settings().UPLOAD_DIR).resolve()
    full_path = (upload_dir / relative_path).resolve()
    # Prevent path traversal — resolved path must stay inside UPLOAD_DIR
    if not full_path.is_relative_to(upload_dir):
        raise ValueError("Invalid storage path: path traversal detected")
    return full_path


def delete_run_files(user_id: str, run_id: str) -> None:
    """Delete all uploaded files for a run."""
    upload_dir = Path(get_settings().UPLOAD_DIR).resolve()
    dir_path = (upload_dir / user_id / run_id).resolve()
    # Prevent path traversal — resolved path must stay inside UPLOAD_DIR
    if not dir_path.is_relative_to(upload_dir):
        return
    if dir_path.exists():
        shutil.rmtree(dir_path, ignore_errors=True)


def read_text_file(storage_path: str, max_chars: int = 50_000) -> str:
    """Read a text file from disk, truncated to max_chars."""
    full_path = resolve_path(storage_path)
    with open(full_path, "r", encoding="utf-8", errors="replace") as f:
        return f.read(max_chars)


def read_pdf_file(storage_path: str, max_pages: int = 20, max_chars: int = 60_000) -> str:
    """Extract text from a PDF file on disk with early exit on char budget."""
    from pypdf import PdfReader

    reader = PdfReader(resolve_path(storage_path))
    total_pages = len(reader.pages)
    pages_to_read = min(total_pages, max_pages)

    lines = [f"PDF: {total_pages} pages, extracted {pages_to_read}\n"]
    total_chars = 0
    for i in range(pages_to_read):
        text = reader.pages[i].extract_text() or ""
        total_chars += len(text)
        lines.append(f"--- Page {i + 1} ---\n{text.strip()}")
        if total_chars >= max_chars:
            break

    return "\n\n".join(lines)
