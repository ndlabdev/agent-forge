import asyncio
import io
from typing import Any

import httpx

from app.tools._ssrf import check_ssrf
from app.tools.base import Tool

_MAX_PDF_SIZE = 10 * 1024 * 1024  # 10MB
_MAX_PAGES = 50
_REQUEST_TIMEOUT = 30


class PdfReadTool(Tool):
    name = "pdf_read"
    description = "Download a PDF from a URL and extract its text content."
    input_schema = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "URL of the PDF file",
            },
            "pages": {
                "type": "string",
                "description": "Page range to extract, e.g. '1-5' or '1,3,5'. Default: all",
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
        from app.tools._ssrf import safe_async_client

        # SSRF check
        resolved_ip = await check_ssrf(url)

        # Download PDF with streaming size check
        async with safe_async_client(resolved_ip, timeout=_REQUEST_TIMEOUT) as client:
            async with client.stream("GET", url) as resp:
                if resp.status_code != 200:
                    return f"Error: failed to download PDF — HTTP {resp.status_code}"

                # Check Content-Length header first if available
                cl = resp.headers.get("content-length")
                if cl and int(cl) > _MAX_PDF_SIZE:
                    return f"Error: PDF too large ({int(cl) // 1024 // 1024}MB). Maximum is {_MAX_PDF_SIZE // 1024 // 1024}MB."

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

    lines = [f"PDF: {total_pages} pages total, extracting {len(page_indices)} pages\n"]

    for idx in page_indices:
        page = reader.pages[idx]
        text = page.extract_text() or ""
        lines.append(f"--- Page {idx + 1} ---\n{text.strip()}")

    return "\n\n".join(lines)
