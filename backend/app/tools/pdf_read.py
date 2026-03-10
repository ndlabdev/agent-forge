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
    description = (
        "Download a PDF from a URL and extract its text content. "
        "Supports up to 10MB PDF files and 50 pages. "
        "Returns the extracted text organized by page number."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "URL of the PDF file to read (must be http or https)",
            },
            "pages": {
                "type": "string",
                "description": (
                    "Optional page range to extract (e.g. '1-5', '1,3,5', '2-10'). "
                    "Defaults to all pages (up to 50)."
                ),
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
        # SSRF check
        await check_ssrf(url)

        # Download PDF
        async with httpx.AsyncClient(timeout=_REQUEST_TIMEOUT, follow_redirects=True) as client:
            resp = await client.get(url)

        if resp.status_code != 200:
            return f"Error: failed to download PDF — HTTP {resp.status_code}"

        content_length = len(resp.content)
        if content_length > _MAX_PDF_SIZE:
            return f"Error: PDF too large ({content_length // 1024 // 1024}MB). Maximum is {_MAX_PDF_SIZE // 1024 // 1024}MB."

        # Extract text in executor (CPU-bound)
        loop = asyncio.get_running_loop()
        try:
            text = await loop.run_in_executor(
                None, _extract_text, resp.content, pages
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
