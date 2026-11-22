"""OCR of scanned knowledge-base pages (core/kb_ocr.py): off unless turned on
and installed, bounded per document and per page, a failing page skipped.
Tesseract itself is faked; tests/test_kb_ingest_eval_pg.py runs the real one."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.config import get_settings
from app.core import kb_ocr

pytesseract = pytest.importorskip("pytesseract")


class _Page:
    def __init__(self, number=1, width=612, height=792):
        self.page_number, self.width, self.height = number, width, height
        self.resolutions: list[int] = []

    def to_image(self, resolution):
        self.resolutions.append(resolution)
        return SimpleNamespace(original=f"image of page {self.page_number}")


@pytest.fixture
def ocr_on(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "KB_OCR_ENABLED", True)
    monkeypatch.setattr(settings, "KB_OCR_TESSERACT_CMD", "/usr/bin/tesseract")
    monkeypatch.setattr(settings, "KB_OCR_MAX_PAGES", 2)
    monkeypatch.setattr(settings, "KB_OCR_LANGUAGES", "eng+vie")
    calls: list[dict] = []

    def read(image, lang, timeout):
        calls.append({"image": image, "lang": lang, "timeout": timeout})
        if image == "image of page 9":
            raise RuntimeError("Tesseract process timeout")
        return f"  Line one of {image}  \n\n\n\nLine two\f"
    monkeypatch.setattr(pytesseract, "image_to_string", read)
    monkeypatch.setattr(pytesseract, "get_languages", lambda config="": ["eng", "osd"])
    return calls


def test_off_unless_turned_on(monkeypatch):
    monkeypatch.setattr(get_settings(), "KB_OCR_ENABLED", False)
    assert kb_ocr.engine() is None


def test_off_when_tesseract_is_not_installed(monkeypatch):
    monkeypatch.setattr(get_settings(), "KB_OCR_ENABLED", True)
    monkeypatch.setattr(get_settings(), "KB_OCR_TESSERACT_CMD", "")
    monkeypatch.setattr(kb_ocr.shutil, "which", lambda _cmd: None)
    assert kb_ocr.engine() is None


def test_reads_a_page_in_the_installed_languages_and_tidies_the_text(ocr_on):
    read = kb_ocr.engine()
    assert read(_Page()) == "Line one of image of page 1\n\nLine two"
    assert ocr_on[0]["lang"] == "eng" and ocr_on[0]["timeout"] == get_settings().KB_OCR_PAGE_TIMEOUT_SECONDS


def test_stops_after_the_page_budget_of_one_document(ocr_on):
    read = kb_ocr.engine()
    assert [bool(read(_Page(i))) for i in (1, 2, 3)] == [True, True, False]
    assert len(ocr_on) == 2
    assert kb_ocr.engine()(_Page(4))  # the next document has its own budget


def test_a_page_that_fails_is_skipped(ocr_on):
    assert kb_ocr.engine()(_Page(9)) is None


def test_an_oversized_page_is_rendered_at_a_lower_resolution(ocr_on):
    letter, poster = _Page(1), _Page(2, width=72 * 60, height=72 * 40)
    read = kb_ocr.engine()
    read(letter)
    read(poster)
    assert letter.resolutions == [200]
    assert poster.resolutions[0] < 200 and (60 * poster.resolutions[0]) * (40 * poster.resolutions[0]) <= 25_000_000
