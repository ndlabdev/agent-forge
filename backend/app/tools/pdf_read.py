import asyncio
import io
from typing import Any
from urllib.parse import urlparse

from app.tools.base import Tool

_ALLOWED_SCHEMES = {"http", "https"}

_MAX_PDF_SIZE = 10 * 1024 * 1024  # 10MB
_MAX_PAGES = 50
_REQUEST_TIMEOUT = 30


class PdfReadTool(Tool):
    name = "pdf_read"
    parallel_safe = True  # reads only
    description = "Extract text content from a PDF at a given URL."
    input_schema = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
            },
            "pages": {
                "type": "string",
                "description": "e.g. '1-5' or '1,3,5'",
            },
        },
        "required": ["url"],
    }

    async def _run(
        self,
        url: str,
        pages: str | None = None,
        **kwargs: Any,
    ) -> str:
        from app.tools._ssrf import resolve_pinned, safe_async_client

        parsed = urlparse(url)
        if parsed.scheme not in _ALLOWED_SCHEMES:
            return f"Error: URL scheme '{parsed.scheme}' not allowed. Use http or https."
        # SSRF check + pin the connection to the validated IP (defeats DNS
        # rebinding); redirects are disabled by safe_async_client.
        pinned_url, host_header, extensions = await resolve_pinned(url)

        # Download PDF. `safe_async_client` disables redirects so SSRF can't
        # bounce us to an internal address mid-fetch.
        async with safe_async_client(timeout=_REQUEST_TIMEOUT) as client:
            async with client.stream("GET", pinned_url, headers={"Host": host_header}, extensions=extensions) as resp:
                # Reject redirects + non-200 explicitly (no silent follow).
                if resp.status_code != 200:
                    return f"Error: failed to download PDF — HTTP {resp.status_code}"

                content_length = resp.headers.get("content-length")
                if content_length:
                    try:
                        cl = int(content_length)
                    except ValueError:
                        cl = 0
                    if cl > _MAX_PDF_SIZE:
                        return f"Error: PDF too large ({cl // 1024 // 1024}MB). Maximum is {_MAX_PDF_SIZE // 1024 // 1024}MB."

                # Stream with size limit
                chunks: list[bytes] = []
                total_size = 0
                async for chunk in resp.aiter_bytes():
                    total_size += len(chunk)
                    if total_size > _MAX_PDF_SIZE:
                        return f"Error: PDF too large (>{_MAX_PDF_SIZE // 1024 // 1024}MB). Maximum is {_MAX_PDF_SIZE // 1024 // 1024}MB."
                    chunks.append(chunk)
                pdf_bytes = b"".join(chunks)

        # Extract text in executor (CPU-bound)
        loop = asyncio.get_running_loop()
        try:
            text = await loop.run_in_executor(
                None, _extract_text, pdf_bytes, pages
            )
        except Exception as exc:
            return f"Error extracting PDF text: {exc!s}"[:500]

        if not text.strip():
            return "PDF was read successfully but no extractable text was found (the PDF may contain only images)."

        return text


def _parse_page_range(pages_str: str, total_pages: int) -> list[int]:
    """Parse page range string into list of 0-based page indices."""
    result: set[int] = set()

    for part in pages_str.split(","):
        part = part.strip()
        if "-" in part:
            start_str, end_str = part.split("-", 1)
            start = max(1, int(start_str.strip()))
            end = min(total_pages, int(end_str.strip()))
            result.update(range(start - 1, end))
        else:
            page = int(part.strip())
            if 1 <= page <= total_pages:
                result.add(page - 1)

    return sorted(result)


def _extract_text(pdf_bytes: bytes, pages_str: str | None) -> str:
    """Extract text from PDF bytes using pypdf."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(pdf_bytes))
    total_pages = len(reader.pages)

    if pages_str:
        page_indices = _parse_page_range(pages_str, total_pages)
    else:
        page_indices = list(range(min(total_pages, _MAX_PAGES)))

    lines = [f"{total_pages} pages, showing {len(page_indices)}:"]
    for idx in page_indices:
        page = reader.pages[idx]
        text = (page.extract_text() or "").strip()
        lines.append(f"[p{idx + 1}]\n{text}")

    return "\n\n".join(lines)
