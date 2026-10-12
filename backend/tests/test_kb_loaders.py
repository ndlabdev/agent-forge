"""Knowledge-base loaders: Word and HTML become Markdown that keeps its
headings, so chunks know their section — and unsafe files are refused."""

from __future__ import annotations

import io
import zipfile

import pytest

from app.core import kb_loaders
from app.core.chunking import chunk_document
from app.core.kb_loaders import DocumentError, to_markdown
from app.schemas.knowledge_base import DOCX_TYPE, HTML_TYPE


def _docx() -> bytes:
    import docx
    document = docx.Document()
    document.add_heading("Chính sách hoàn tiền", level=1)
    document.add_paragraph("Khách hàng được hoàn tiền trong 30 ngày.")
    document.add_heading("Điều kiện", level=2)
    document.add_paragraph("Còn hoá đơn", style="List Bullet")
    document.add_paragraph("Chưa sử dụng", style="List Bullet")
    table = document.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text, table.rows[0].cells[1].text = "Gói", "Phí | VND"
    table.rows[1].cells[0].text, table.rows[1].cells[1].text = "Pro", "290000"
    document.add_heading("Liên hệ", level=1)
    document.add_paragraph("support@example.com")
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


HTML = """<!doctype html><html><head><meta charset="utf-8"><title>Hướng dẫn cài đặt</title>
<style>p{color:red}</style><script>track('secret-token')</script></head><body>
<nav>Trang chủ | Giới thiệu</nav>
<h1>Cài đặt</h1><p>Chạy trình cài đặt.</p>
<h2>Tuỳ chọn</h2><p>Dùng <b>--fast</b> để bỏ qua kiểm tra.</p><ul><li>Cần quyền admin</li></ul>
<h1>Gỡ bỏ</h1><p>Xoá thư mục ứng dụng.</p>
<footer>© 2026 Example</footer></body></html>""".encode()


class TestDocx:
    def test_headings_lists_and_tables_become_markdown_in_order(self):
        md = to_markdown(_docx(), DOCX_TYPE, max_chars=10_000)
        assert md.splitlines()[0] == "# Chính sách hoàn tiền"
        assert "## Điều kiện\n\n- Còn hoá đơn\n\n- Chưa sử dụng" in md
        assert "| Gói | Phí \\| VND |\n| --- | --- |\n| Pro | 290000 |" in md
        assert md.index("## Điều kiện") < md.index("| Gói") < md.index("# Liên hệ")

    def test_chunks_know_their_section(self):
        chunks = chunk_document(to_markdown(_docx(), DOCX_TYPE, max_chars=10_000), "text/markdown")
        sections = {c.section for c in chunks}
        assert "Chính sách hoàn tiền > Điều kiện" in sections and "Liên hệ" in sections

    def test_stops_at_the_character_budget(self):
        assert len(to_markdown(_docx(), DOCX_TYPE, max_chars=40)) <= 40

    @pytest.mark.parametrize("data", [b"plain text, not a zip", b"PK\x03\x04 broken"])
    def test_refuses_what_is_not_a_word_document(self, data):
        with pytest.raises(DocumentError):
            to_markdown(data, DOCX_TYPE, max_chars=1000)

    def test_refuses_a_zip_that_is_not_a_document(self):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as archive:
            archive.writestr("readme.txt", "hello")
        with pytest.raises(DocumentError, match="Not a Word document"):
            to_markdown(out.getvalue(), DOCX_TYPE, max_chars=1000)

    def test_refuses_a_zip_bomb(self, monkeypatch):
        monkeypatch.setattr(kb_loaders, "MAX_DOCX_UNPACKED_BYTES", 1000)
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("word/document.xml", "0" * 50_000)
        assert len(out.getvalue()) < 1000
        with pytest.raises(DocumentError, match="too large"):
            to_markdown(out.getvalue(), DOCX_TYPE, max_chars=1000)


class TestHtml:
    def test_headings_become_markdown_and_boilerplate_is_dropped(self):
        md = to_markdown(HTML, HTML_TYPE, max_chars=10_000)
        assert md.startswith("Hướng dẫn cài đặt\n\n# Cài đặt\n\nChạy trình cài đặt.\n\n## Tuỳ chọn")
        assert "# Gỡ bỏ\n\nXoá thư mục ứng dụng." in md
        for dropped in ("secret-token", "color:red", "Trang chủ", "© 2026"):
            assert dropped not in md

    def test_chunks_know_their_section(self):
        chunks = chunk_document(to_markdown(HTML, HTML_TYPE, max_chars=10_000), "text/markdown")
        by_section = {c.section: c.text for c in chunks}
        assert "Dùng --fast để bỏ qua kiểm tra." in by_section["Cài đặt > Tuỳ chọn"]  # inline <b> stays in its sentence
        assert "Cần quyền admin" in by_section["Cài đặt > Tuỳ chọn"]
        assert "Gỡ bỏ" in by_section

    def test_page_charset_is_honoured(self):
        page = '<html><head><meta charset="windows-1252"></head><body><h1>Menu</h1><p>Café crème 4€</p></body></html>'
        assert "Café crème 4€" in to_markdown(page.encode("windows-1252"), HTML_TYPE, max_chars=1000)

    def test_page_without_headings_is_kept_as_text(self):
        assert to_markdown(b"<p>Just a note.</p>", HTML_TYPE, max_chars=1000) == "Just a note."
