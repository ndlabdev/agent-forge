import hashlib
from typing import Any
from urllib.parse import urlparse

import httpx

from app.tools._ssrf import resolve_pinned
from app.tools.base import Tool

_MAX_CONTENT_SIZE = 5 * 1024 * 1024  # 5MB
_MAX_UPLOADS_PER_RUN = 10
_REQUEST_TIMEOUT = 30

# Only allow known S3-compatible hostnames. AWS hosts always end with
# `.amazonaws.com`; the `.s3.` substring check excludes unrelated AWS services
# (EC2, SQS…) from sneaking through with a forged presigned-URL host.
_S3_AMAZON_SUFFIX = ".amazonaws.com"
_S3_HOST_SUFFIXES = (
    ".r2.cloudflarestorage.com",
    ".storage.googleapis.com",
    ".digitaloceanspaces.com",
    ".blob.core.windows.net",
)


def _is_allowed_s3_host(hostname: str) -> bool:
    # AWS S3: match an "s3" label in the hostname under `.amazonaws.com`,
    # covering virtual-hosted (`bucket.s3.region.amazonaws.com`) and
    # path-style (`s3.region.amazonaws.com`) presigned URLs.
    if hostname.endswith(_S3_AMAZON_SUFFIX) and "s3" in hostname.split("."):
        return True
    return any(hostname.endswith(suffix) for suffix in _S3_HOST_SUFFIXES)


class S3UploadTool(Tool):
    name = "s3_upload"
    description = "Upload content to cloud storage using a pre-signed URL."
    input_schema = {
        "type": "object",
        "properties": {
            "presigned_url": {
                "type": "string",
            },
            "content": {
                "type": "string",
            },
            "content_type": {
                "type": "string",
                "description": "MIME type",
            },
            "filename": {
                "type": "string",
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

        # Validate URL scheme — https only. Real presigned URLs are always
        # TLS; an http:// URL would leak the body and content-type headers.
        parsed = urlparse(presigned_url)
        if parsed.scheme != "https":
            return "Error: presigned URL must use https"

        hostname = (parsed.hostname or "").lower()
        if not _is_allowed_s3_host(hostname):
            return (
                "Error: presigned URL must point to a known S3-compatible provider "
                "(AWS S3, Cloudflare R2, GCS, DigitalOcean Spaces, Azure Blob)"
            )

        # SSRF check + pin the connection to the validated IP (defeats DNS
        # rebinding); Host/SNI stay on the hostname so the presigned signature
        # and TLS still validate.
        pinned_url, host_header, extensions = await resolve_pinned(presigned_url)

        # Check content size
        content_bytes = content.encode("utf-8")
        if len(content_bytes) > _MAX_CONTENT_SIZE:
            return f"Error: content exceeds {_MAX_CONTENT_SIZE // 1024 // 1024}MB limit"

        # Calculate content hash for verification
        content_hash = hashlib.md5(content_bytes).hexdigest()[:8]

        async with httpx.AsyncClient(timeout=_REQUEST_TIMEOUT, follow_redirects=False) as client:
            resp = await client.put(
                pinned_url,
                content=content_bytes,
                headers={"Content-Type": content_type, "Host": host_header},
                extensions=extensions,
            )

        if resp.status_code in (200, 201, 204):
            size_kb = len(content_bytes) / 1024
            display_name = filename or "content"
            return f"Uploaded {display_name} ({size_kb:.1f}KB, md5={content_hash})"

        return f"Upload failed: HTTP {resp.status_code} — {resp.text[:200]}"
