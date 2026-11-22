"""OCR for knowledge-base PDF pages that have no text layer (scans) — an
optional step of the worker's ingestion (KB_OCR_ENABLED).

Tesseract, run locally in the worker: nothing leaves the platform, no
per-page cost. A page is rendered (pypdfium2, through pdfplumber) and
recognised in the languages asked for that are installed (KB_OCR_LANGUAGES,
"eng+vie" by default). Bounded: KB_OCR_MAX_PAGES pages per document, a
timeout per page, and a pixel cap on the rendered image so an oversized
page can't exhaust the worker's memory. A page that fails is skipped; the
document goes on with the others.
"""

from __future__ import annotations

import logging
import math
import re
import shutil
from collections.abc import Callable
from typing import Any

from app.config import get_settings

logger = logging.getLogger(__name__)

_DPI = 200
_MAX_PIXELS = 25_000_000  # ≈ an A4 page at 400 DPI


def engine() -> Callable[[Any], str | None] | None:
    """Reads one pdfplumber page, or None when OCR is off or unavailable here.
    One engine per document: it counts that document's pages."""
    settings = get_settings()
    if not settings.KB_OCR_ENABLED:
        return None
    try:
        import pytesseract
    except ImportError:
        logger.warning("kb_ocr_unavailable reason=pytesseract_missing")
        return None
    cmd = settings.KB_OCR_TESSERACT_CMD or shutil.which("tesseract")
    if not cmd:
        logger.warning("kb_ocr_unavailable reason=tesseract_missing")
        return None
    pytesseract.pytesseract.tesseract_cmd = cmd
    langs = _languages(pytesseract, settings.KB_OCR_LANGUAGES)
    left = {"pages": settings.KB_OCR_MAX_PAGES}
    timeout = settings.KB_OCR_PAGE_TIMEOUT_SECONDS

    def read(page: Any) -> str | None:
        if left["pages"] <= 0:
            return None
        left["pages"] -= 1
        try:
            image = page.to_image(resolution=_resolution(page)).original
            text = pytesseract.image_to_string(image, lang=langs, timeout=timeout)
        except Exception as exc:  # noqa: BLE001 — one page; the document goes on
            logger.warning("kb_ocr_page_failed page=%s err=%s", getattr(page, "page_number", "?"), type(exc).__name__)
            return None
        return _clean(text) or None

    return read


def _languages(pytesseract: Any, wanted: str) -> str:
    try:
        installed = set(pytesseract.get_languages(config=""))
    except Exception:  # noqa: BLE001
        installed = set()
    langs = [lang for lang in wanted.split("+") if lang and (not installed or lang in installed)]
    missing = [lang for lang in wanted.split("+") if lang and installed and lang not in installed]
    if missing:
        logger.warning("kb_ocr_languages_missing langs=%s", ",".join(missing))
    return "+".join(langs) or "eng"


def _resolution(page: Any) -> int:
    """DPI to render at: _DPI, lower for a page so large it would pass _MAX_PIXELS."""
    inches = max(page.width, 1) / 72 * max(page.height, 1) / 72
    return max(50, min(_DPI, int(math.sqrt(_MAX_PIXELS / inches))))


def _clean(text: str) -> str:
    """Tesseract's lines, trimmed; blank-line paragraphs kept, form feeds dropped."""
    text = text.replace("\f", "\n")
    lines = [line.strip() for line in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
