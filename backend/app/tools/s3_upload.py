import hashlib
from typing import Any
from urllib.parse import urlparse

import httpx

from app.tools._ssrf import check_ssrf
from app.tools.base import Tool

_MAX_CONTENT_SIZE = 5 * 1024 * 1024  # 5MB
_MAX_UPLOADS_PER_RUN = 10
_REQUEST_TIMEOUT = 30

# Only allow known S3-compatible hostnames
_S3_HOST_PATTERNS = (
    ".s3.amazonaws.com",
    ".s3.us-",
    ".s3.eu-",
    ".s3.ap-",
    ".r2.cloudflarestorage.com",
    ".storage.googleapis.com",
    ".digitaloceanspaces.com",
    ".blob.core.windows.net",
)


class S3UploadTool(Tool):
    name = "s3_upload"
    description = (
        "Upload content to an S3-compatible storage bucket using a pre-signed URL. "
        "The pre-signed URL must be generated beforehand and provided as input. "
        "Supports text and binary content. "
        f"Max upload size: {_MAX_CONTENT_SIZE // 1024 // 1024}MB. "
        f"Limited to {_MAX_UPLOADS_PER_RUN} uploads per run."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "presigned_url": {
                "type": "string",
                "description": "Pre-signed S3 PUT URL for uploading",
            },
            "content": {
                "type": "string",
                "description": "Content to upload (text)",
            },
            "content_type": {
                "type": "string",
                "description": "MIME type of the content (e.g. 'text/plain', 'application/json', 'text/csv'). Default: text/plain",
            },
            "filename": {
                "type": "string",
                "description": "Original filename for reference (optional, not used in upload)",
            },
        },
        "required": ["presigned_url", "content"],
    }

    def __init__(self) -> None:
        super().__init__()
        self._upload_count = 0

    async def _run(
        self,
        presigned_url: str,
        content: str,
        content_type: str = "text/plain",
        filename: str | None = None,
        **kwargs: Any,
    ) -> str:
        self._upload_count += 1
        if self._upload_count > _MAX_UPLOADS_PER_RUN:
            return f"Error: upload limit reached ({_MAX_UPLOADS_PER_RUN} per run)"

        # Validate URL scheme
        parsed = urlparse(presigned_url)
        if parsed.scheme not in ("http", "https"):
            return "Error: presigned URL must use http or https"

        # Validate hostname is a known S3-compatible provider
        hostname = (parsed.hostname or "").lower()
        if not any(hostname.endswith(p) for p in _S3_HOST_PATTERNS):
            return (
                "Error: presigned URL must point to a known S3-compatible provider "
                "(AWS S3, Cloudflare R2, GCS, DigitalOcean Spaces, Azure Blob)"
            )

        # SSRF check — validate resolved IP is not internal
        await check_ssrf(presigned_url)

        # Check content size
        content_bytes = content.encode("utf-8")
        if len(content_bytes) > _MAX_CONTENT_SIZE:
            return f"Error: content exceeds {_MAX_CONTENT_SIZE // 1024 // 1024}MB limit"

        # Calculate content hash for verification
        content_hash = hashlib.md5(content_bytes).hexdigest()[:8]

        async with httpx.AsyncClient(timeout=_REQUEST_TIMEOUT, follow_redirects=False) as client:
            resp = await client.put(
                presigned_url,
                content=content_bytes,
                headers={"Content-Type": content_type},
            )

        if resp.status_code in (200, 201, 204):
            size_kb = len(content_bytes) / 1024
            display_name = filename or "content"
            return (
                f"Upload successful: '{display_name}' "
                f"({size_kb:.1f}KB, hash: {content_hash}) "
                f"({self._upload_count}/{_MAX_UPLOADS_PER_RUN} uploads used)"
            )

        return f"Upload failed: HTTP {resp.status_code} — {resp.text[:200]}"
