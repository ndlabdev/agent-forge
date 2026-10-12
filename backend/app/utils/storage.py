"""File storage utility with pluggable backends (local disk / S3).

Files are stored at {user_id}/{sub_dir}/{uuid}_{filename}.
The active backend is chosen via settings.STORAGE_BACKEND ("local" | "s3").
"""

from __future__ import annotations

import asyncio
import io
import logging
import os
import re
import shutil
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

import aiofiles
from fastapi import UploadFile

from app.config import get_settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_FILENAME_RE = re.compile(r"[^a-zA-Z0-9._-]")
_MAX_FILENAME_LEN = 100
_CHUNK_SIZE = 64 * 1024  # 64KB

# Extension allowlist — secondary validation alongside MIME type
_ALLOWED_EXTENSIONS = frozenset({
    ".pdf", ".txt", ".csv", ".md",
    ".png", ".jpg", ".jpeg", ".webp",
    ".mp3", ".wav", ".m4a", ".webm", ".ogg", ".mpga", ".mp4",
})

# Leading magic bytes for the media types we accept. Both the upload MIME type
# and the extension are client-supplied, so a non-media payload can be labelled
# image/png (or audio/mpeg) and slip past the allowlists. We never decode media
# server-side, but a spoofed file wastes a provider round-trip (vision/transcribe)
# and weakens validation — so we fingerprint the first bytes as defence-in-depth.
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_JPEG_SIGNATURE = b"\xff\xd8\xff"


def _verify_media_signature(head: bytes, content_type: str) -> bool:
    """Return True if *head* matches the declared image/audio *content_type*.

    Only types in the allowlist are fingerprinted; every other type passes
    through (it is validated by the extension/MIME allowlist instead).
    """
    # ── Images ──
    if content_type == "image/png":
        return head.startswith(_PNG_SIGNATURE)
    if content_type == "image/jpeg":
        return head.startswith(_JPEG_SIGNATURE)
    if content_type == "image/webp":
        # RIFF<4-byte little-endian size>WEBP
        return len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    # ── Audio ──
    if content_type in ("audio/mpeg", "audio/mp3"):
        # ID3v2 tag, or a raw MPEG-audio frame sync (11 set bits: FF Ex/Fx).
        return head.startswith(b"ID3") or (
            len(head) >= 2 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0
        )
    if content_type in ("audio/wav", "audio/x-wav"):
        # RIFF<size>WAVE
        return len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WAVE"
    if content_type == "audio/ogg":
        return head.startswith(b"OggS")
    if content_type == "audio/webm":
        # EBML header (shared with Matroska)
        return head.startswith(b"\x1aE\xdf\xa3")
    if content_type in ("audio/mp4", "audio/x-m4a", "audio/m4a"):
        # ISO base media: bytes 4..8 are the 'ftyp' box type
        return len(head) >= 8 and head[4:8] == b"ftyp"
    return True

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def sanitize_filename(name: str) -> str:
    """Sanitize filename: strip path separators, replace unsafe chars, limit length."""
    name = os.path.basename(name)
    name = _FILENAME_RE.sub("_", name)
    if len(name) > _MAX_FILENAME_LEN:
        stem, _, ext = name.rpartition(".")
        name = f"{stem[:_MAX_FILENAME_LEN - len(ext) - 1]}.{ext}" if ext else name[:_MAX_FILENAME_LEN]
    return name or "file"


def _validate_upload(file: UploadFile) -> tuple[str, str, str]:
    """Validate MIME type and extension. Returns (content_type, safe_name, ext)."""
    settings = get_settings()

    content_type = file.content_type or "application/octet-stream"
    if content_type not in settings.UPLOAD_ALLOWED_TYPES:
        raise ValueError(
            f"File type '{content_type}' is not allowed. "
            f"Allowed: {', '.join(settings.UPLOAD_ALLOWED_TYPES)}"
        )

    safe_name = sanitize_filename(file.filename or "upload")
    _, ext = os.path.splitext(safe_name)
    if ext.lower() not in _ALLOWED_EXTENSIONS:
        raise ValueError(
            f"File extension '{ext}' is not allowed. "
            f"Allowed: {', '.join(sorted(_ALLOWED_EXTENSIONS))}"
        )

    return content_type, safe_name, ext


# ---------------------------------------------------------------------------
# Abstract backend
# ---------------------------------------------------------------------------


class StorageBackend(ABC):
    """Protocol for pluggable file storage."""

    @abstractmethod
    async def save(
        self, user_id: str, sub_dir: str, file: UploadFile, max_bytes: int | None = None,
    ) -> dict[str, Any]:
        """Save an uploaded file and return metadata dict.

        *max_bytes* overrides the default per-file size cap (e.g. larger audio).
        """

    @abstractmethod
    async def save_bytes(self, relative_path: str, data: bytes, content_type: str) -> None:
        """Store server-generated bytes (tool output) at *relative_path*."""

    @abstractmethod
    async def delete_dir(self, relative_dir: str) -> None:
        """Delete a directory of files."""

    @abstractmethod
    async def delete_file(self, relative_path: str) -> None:
        """Delete a single file."""

    @abstractmethod
    async def read_file(self, relative_path: str, max_bytes: int = 0) -> bytes:
        """Read file content. If *max_bytes* is 0, read the entire file."""

    @abstractmethod
    async def generate_download_url(
        self,
        relative_path: str,
        filename: str,
        expires_in: int = 3600,
    ) -> str | None:
        """Return a presigned download URL, or None if not supported."""


# ---------------------------------------------------------------------------
# Local disk backend
# ---------------------------------------------------------------------------


class LocalStorageBackend(StorageBackend):
    """Stores files on the local filesystem under UPLOAD_DIR."""

    def _upload_dir(self) -> Path:
        return Path(get_settings().UPLOAD_DIR).resolve()

    # -- save ---------------------------------------------------------------

    async def save(
        self, user_id: str, sub_dir: str, file: UploadFile, max_bytes: int | None = None,
    ) -> dict[str, Any]:
        settings = get_settings()
        size_cap = max_bytes if max_bytes is not None else settings.UPLOAD_MAX_FILE_SIZE_MB * 1024 * 1024
        content_type, safe_name, _ = _validate_upload(file)

        file_id = uuid.uuid4().hex[:12]
        storage_name = f"{file_id}_{safe_name}"
        upload_dir = Path(settings.UPLOAD_DIR).resolve()
        dir_path = Path(settings.UPLOAD_DIR) / user_id / sub_dir
        # Prevent path traversal via crafted user_id or sub_dir
        if not dir_path.resolve().is_relative_to(upload_dir):
            raise ValueError("Invalid storage path: path traversal detected")
        await asyncio.to_thread(dir_path.mkdir, parents=True, exist_ok=True)
        file_path = dir_path / storage_name

        total_size = 0
        first_chunk = True
        try:
            async with aiofiles.open(file_path, "wb") as f:
                while chunk := await file.read(_CHUNK_SIZE):
                    if first_chunk:
                        if not _verify_media_signature(chunk, content_type):
                            raise ValueError(
                                f"File '{safe_name}' content does not match its declared "
                                f"type ({content_type})"
                            )
                        first_chunk = False
                    total_size += len(chunk)
                    if total_size > size_cap:
                        raise ValueError(
                            f"File '{safe_name}' exceeds the {size_cap // (1024 * 1024)}MB limit"
                        )
                    await f.write(chunk)
        except Exception:
            await asyncio.to_thread(file_path.unlink, missing_ok=True)
            raise

        if total_size == 0:
            await asyncio.to_thread(file_path.unlink, missing_ok=True)
            raise ValueError("Empty file uploads are not allowed")

        relative_path = f"{user_id}/{sub_dir}/{storage_name}"
        return {
            "id": file_id,
            "filename": safe_name,
            "content_type": content_type,
            "size": total_size,
            "storage_path": relative_path,
            "source": "upload",
        }

    async def save_bytes(self, relative_path: str, data: bytes, content_type: str) -> None:
        file_path = self.resolve_path(relative_path)
        await asyncio.to_thread(file_path.parent.mkdir, parents=True, exist_ok=True)
        async with aiofiles.open(file_path, "wb") as f:
            await f.write(data)

    # -- delete -------------------------------------------------------------

    async def delete_dir(self, relative_dir: str) -> None:
        upload_dir = self._upload_dir()
        dir_path = (upload_dir / relative_dir).resolve()
        if not dir_path.is_relative_to(upload_dir):
            return
        if dir_path.exists():
            await asyncio.to_thread(shutil.rmtree, dir_path, ignore_errors=True)

    async def delete_file(self, relative_path: str) -> None:
        upload_dir = self._upload_dir()
        file_path = (upload_dir / relative_path).resolve()
        if not file_path.is_relative_to(upload_dir):
            return
        if file_path.exists():
            await asyncio.to_thread(file_path.unlink, missing_ok=True)

    # -- read ---------------------------------------------------------------

    async def read_file(self, relative_path: str, max_bytes: int = 0) -> bytes:
        upload_dir = self._upload_dir()
        file_path = (upload_dir / relative_path).resolve()
        if not file_path.is_relative_to(upload_dir):
            raise ValueError("Invalid storage path: path traversal detected")
        async with aiofiles.open(file_path, "rb") as f:
            if max_bytes > 0:
                return await f.read(max_bytes)
            return await f.read()

    # -- download URL -------------------------------------------------------

    async def generate_download_url(
        self,
        relative_path: str,
        filename: str,
        expires_in: int = 3600,
    ) -> str | None:
        return None

    # -- local-only helpers -------------------------------------------------

    def resolve_path(self, relative_path: str) -> Path:
        """Resolve a relative storage path to an absolute path."""
        upload_dir = self._upload_dir()
        full_path = (upload_dir / relative_path).resolve()
        if not full_path.is_relative_to(upload_dir):
            raise ValueError("Invalid storage path: path traversal detected")
        return full_path


# ---------------------------------------------------------------------------
# S3 / R2 / MinIO backend
# ---------------------------------------------------------------------------


class S3StorageBackend(StorageBackend):
    """Stores files in an S3-compatible bucket via aioboto3."""

    def __init__(self) -> None:
        import aioboto3
        self._session = aioboto3.Session()

    def _client_kwargs(self) -> dict[str, Any]:
        settings = get_settings()
        kwargs: dict[str, Any] = {
            "region_name": settings.S3_REGION or None,
            "aws_access_key_id": settings.S3_ACCESS_KEY_ID or None,
            "aws_secret_access_key": settings.S3_SECRET_ACCESS_KEY or None,
        }
        if settings.S3_ENDPOINT_URL:
            kwargs["endpoint_url"] = settings.S3_ENDPOINT_URL
        return kwargs

    @property
    def _bucket(self) -> str:
        return get_settings().S3_BUCKET

    # -- save ---------------------------------------------------------------

    async def save(
        self, user_id: str, sub_dir: str, file: UploadFile, max_bytes: int | None = None,
    ) -> dict[str, Any]:
        settings = get_settings()
        size_cap = max_bytes if max_bytes is not None else settings.UPLOAD_MAX_FILE_SIZE_MB * 1024 * 1024
        content_type, safe_name, _ = _validate_upload(file)

        file_id = uuid.uuid4().hex[:12]
        storage_name = f"{file_id}_{safe_name}"
        key = f"{user_id}/{sub_dir}/{storage_name}"

        # Read all chunks while enforcing the size limit, then upload.
        buf = io.BytesIO()
        total_size = 0
        first_chunk = True
        while chunk := await file.read(_CHUNK_SIZE):
            if first_chunk:
                if not _verify_media_signature(chunk, content_type):
                    raise ValueError(
                        f"File '{safe_name}' content does not match its declared "
                        f"type ({content_type})"
                    )
                first_chunk = False
            total_size += len(chunk)
            if total_size > size_cap:
                raise ValueError(
                    f"File '{safe_name}' exceeds the {size_cap // (1024 * 1024)}MB limit"
                )
            buf.write(chunk)

        if total_size == 0:
            raise ValueError("Empty file uploads are not allowed")

        buf.seek(0)

        async with self._session.client("s3", **self._client_kwargs()) as s3:
            await s3.upload_fileobj(
                buf,
                self._bucket,
                key,
                ExtraArgs={"ContentType": content_type},
            )

        return {
            "id": file_id,
            "filename": safe_name,
            "content_type": content_type,
            "size": total_size,
            "storage_path": key,
            "source": "upload",
        }

    async def save_bytes(self, relative_path: str, data: bytes, content_type: str) -> None:
        async with self._session.client("s3", **self._client_kwargs()) as s3:
            await s3.put_object(Bucket=self._bucket, Key=relative_path, Body=data, ContentType=content_type)

    # -- delete -------------------------------------------------------------

    async def delete_dir(self, relative_dir: str) -> None:
        prefix = relative_dir.rstrip("/") + "/"
        async with self._session.client("s3", **self._client_kwargs()) as s3:
            paginator = s3.get_paginator("list_objects_v2")
            async for page in paginator.paginate(Bucket=self._bucket, Prefix=prefix):
                objects = page.get("Contents", [])
                if not objects:
                    continue
                delete_req = {"Objects": [{"Key": obj["Key"]} for obj in objects]}
                await s3.delete_objects(Bucket=self._bucket, Delete=delete_req)

    async def delete_file(self, relative_path: str) -> None:
        async with self._session.client("s3", **self._client_kwargs()) as s3:
            await s3.delete_object(Bucket=self._bucket, Key=relative_path)

    # -- read ---------------------------------------------------------------

    async def read_file(self, relative_path: str, max_bytes: int = 0) -> bytes:
        kwargs: dict[str, Any] = {"Bucket": self._bucket, "Key": relative_path}
        if max_bytes > 0:
            kwargs["Range"] = f"bytes=0-{max_bytes - 1}"

        async with self._session.client("s3", **self._client_kwargs()) as s3:
            resp = await s3.get_object(**kwargs)
            async with resp["Body"] as stream:
                return await stream.read()

    # -- download URL -------------------------------------------------------

    async def generate_download_url(
        self,
        relative_path: str,
        filename: str,
        expires_in: int = 0,
    ) -> str | None:
        settings = get_settings()
        if expires_in <= 0:
            expires_in = settings.S3_PRESIGN_EXPIRES

        # SEC-H11: encode the filename per RFC 5987 so it can't break out of
        # the quoted Content-Disposition header (e.g. via embedded `"` or
        # newline). Falls back to a quoted ASCII variant for legacy clients.
        from urllib.parse import quote
        safe_ascii = quote(filename, safe="").replace('"', "")
        rfc5987 = quote(filename, safe="")
        disposition = (
            f'attachment; filename="{safe_ascii}"; '
            f"filename*=UTF-8''{rfc5987}"
        )

        async with self._session.client("s3", **self._client_kwargs()) as s3:
            url: str = await s3.generate_presigned_url(
                "get_object",
                Params={
                    "Bucket": self._bucket,
                    "Key": relative_path,
                    "ResponseContentDisposition": disposition,
                },
                ExpiresIn=expires_in,
            )
            return url


# ---------------------------------------------------------------------------
# Singleton factory
# ---------------------------------------------------------------------------

_backend: StorageBackend | None = None


def get_storage() -> StorageBackend:
    """Return the singleton storage backend based on settings.STORAGE_BACKEND."""
    global _backend
    if _backend is not None:
        return _backend

    backend_type = getattr(get_settings(), "STORAGE_BACKEND", "local").lower()
    if backend_type == "s3":
        _backend = S3StorageBackend()
    elif backend_type == "local":
        _backend = LocalStorageBackend()
    else:
        raise ValueError(f"Unknown STORAGE_BACKEND: '{backend_type}'. Must be 'local' or 's3'.")
    return _backend


# ---------------------------------------------------------------------------
# Backward-compatible module-level functions
# ---------------------------------------------------------------------------


async def save_upload(
    user_id: str,
    run_id: str,
    file: UploadFile,
    max_bytes: int | None = None,
) -> dict[str, Any]:
    """Save an uploaded file for a run. Returns attachment metadata dict.

    *max_bytes* overrides the default per-file size cap (e.g. larger audio).
    """
    return await get_storage().save(user_id, run_id, file, max_bytes=max_bytes)


async def save_generated_file(
    user_id: str,
    run_id: str,
    filename: str,
    data: bytes,
    content_type: str,
) -> dict[str, Any]:
    """Store a file a tool produced for a run (image, audio, document).

    Goes through the configured backend — local disk or S3/R2 — under the
    run's directory, so it is served by GET /files/{run_id}/{id}_{filename}
    (owner-only) and removed with the run. Returns attachment metadata; like
    uploads, `filename` is the clean name and the stored name is `{id}_{filename}`.
    """
    file_id = uuid.uuid4().hex[:12]
    safe_name = sanitize_filename(filename)
    relative_path = f"{user_id}/{run_id}/{file_id}_{safe_name}"
    await get_storage().save_bytes(relative_path, data, content_type)
    return {
        "id": file_id,
        "filename": safe_name,
        "content_type": content_type,
        "size": len(data),
        "storage_path": relative_path,
        "source": "tool",
    }


async def save_ab_test_upload(
    user_id: str,
    test_id: str,
    task_index: int,
    file: UploadFile,
) -> dict[str, Any]:
    """Save an uploaded file for an A/B test task. Returns attachment metadata dict."""
    return await get_storage().save(user_id, f"ab_{test_id}/task_{task_index}", file)


def delete_ab_test_files(user_id: str, test_id: str) -> None:
    """Delete all uploaded files for an A/B test.

    Kept synchronous for backward compatibility (callers use asyncio.to_thread).
    Falls back to asyncio.run() for async backends when no event loop is running.
    """
    backend = get_storage()
    if isinstance(backend, LocalStorageBackend):
        upload_dir = backend._upload_dir()
        dir_path = (upload_dir / user_id / f"ab_{test_id}").resolve()
        if not dir_path.is_relative_to(upload_dir):
            return
        if dir_path.exists():
            shutil.rmtree(dir_path, ignore_errors=True)
    else:
        asyncio.run(backend.delete_dir(f"{user_id}/ab_{test_id}"))


def delete_run_files(user_id: str, run_id: str) -> None:
    """Delete all uploaded files for a run.

    Kept synchronous for backward compatibility (callers use asyncio.to_thread).
    Falls back to asyncio.run() for async backends when no event loop is running.
    """
    backend = get_storage()
    if isinstance(backend, LocalStorageBackend):
        upload_dir = backend._upload_dir()
        dir_path = (upload_dir / user_id / run_id).resolve()
        if not dir_path.is_relative_to(upload_dir):
            return
        if dir_path.exists():
            shutil.rmtree(dir_path, ignore_errors=True)
    else:
        asyncio.run(backend.delete_dir(f"{user_id}/{run_id}"))


def resolve_path(relative_path: str) -> Path:
    """Resolve a relative storage path to an absolute path (local backend only).

    Raises:
        TypeError: If the active backend is not LocalStorageBackend.
        ValueError: If the resolved path escapes the upload directory.
    """
    backend = get_storage()
    if not isinstance(backend, LocalStorageBackend):
        raise TypeError("resolve_path() is only supported with the local storage backend")
    return backend.resolve_path(relative_path)


def read_text_file(storage_path: str, max_chars: int = 50_000) -> str:
    """Read a text file from storage, truncated to max_chars.

    Kept synchronous for backward compatibility (callers use asyncio.to_thread).
    """
    backend = get_storage()
    if isinstance(backend, LocalStorageBackend):
        full_path = backend.resolve_path(storage_path)
        with open(full_path, "r", encoding="utf-8", errors="replace") as f:
            return f.read(max_chars)
    else:
        data = asyncio.run(backend.read_file(storage_path, max_bytes=max_chars * 4))
        return data.decode("utf-8", errors="replace")[:max_chars]


def read_file_bytes(storage_path: str) -> bytes:
    """A stored file's bytes (uploads are size-capped when they are saved).

    Synchronous like its neighbours (callers use asyncio.to_thread).
    """
    backend = get_storage()
    if isinstance(backend, LocalStorageBackend):
        return backend.resolve_path(storage_path).read_bytes()
    return asyncio.run(backend.read_file(storage_path))


def read_pdf_file(
    storage_path: str,
    max_pages: int = 20,
    max_chars: int = 60_000,
) -> str:
    """Extract text from a PDF file in storage with early exit on char budget.

    Kept synchronous for backward compatibility (callers use asyncio.to_thread).
    """
    from pypdf import PdfReader

    backend = get_storage()
    if isinstance(backend, LocalStorageBackend):
        file_path = backend.resolve_path(storage_path)
        reader = PdfReader(file_path)
    else:
        data = asyncio.run(backend.read_file(storage_path))
        reader = PdfReader(io.BytesIO(data))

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


async def generate_download_url(
    relative_path: str,
    filename: str,
    expires_in: int = 0,
) -> str | None:
    """Generate a presigned download URL (S3 only, returns None for local)."""
    return await get_storage().generate_download_url(relative_path, filename, expires_in)
