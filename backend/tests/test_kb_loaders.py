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


class TestHtmlTables:
    def test_a_table_becomes_a_markdown_table_in_its_section(self):
        page = b"""<h1>Plans</h1><p>Prices per month.</p>
        <table><thead><tr><th>Plan</th><th>Price</th></tr></thead>
        <tbody><tr><td>Pro <b>new</b></td><td>$29</td></tr><tr><td>Team</td><td>$99</td></tr></tbody></table>
        <p>Taxes excluded.</p>"""
        md = to_markdown(page, HTML_TYPE, max_chars=10_000)
        assert "Prices per month.\n\n| Plan | Price |\n| --- | --- |\n| Pro new | $29 |\n| Team | $99 |\n\nTaxes excluded." in md
        (chunk,) = chunk_document(md, "text/markdown")
        assert chunk.section == "Plans"

    def test_spanned_cells_short_rows_and_pipes_keep_the_columns(self):
        page = b"""<table><tr><th>Item</th><th>Q1</th><th>Q2</th></tr>
        <tr><td colspan="2">A | B</td><td>3</td></tr><tr><td>C</td></tr></table>"""
        md = to_markdown(page, HTML_TYPE, max_chars=10_000)
        assert md == "| Item | Q1 | Q2 |\n| --- | --- | --- |\n| A \\| B |  | 3 |\n| C |  |  |"

    def test_a_table_inside_a_cell_stays_that_cells_text(self):
        page = b"<table><tr><th>K</th><th>V</th></tr><tr><td>x</td><td><table><tr><td>in</td><td>ner</td></tr></table></td></tr></table>"
        assert to_markdown(page, HTML_TYPE, max_chars=10_000) == "| K | V |\n| --- | --- |\n| x | in ner |"

    def test_a_one_cell_layout_table_is_just_its_text(self):
        assert to_markdown(b"<table><tr><td>Just a note.</td></tr></table>", HTML_TYPE, max_chars=1000) == "Just a note."


class TestPdf:
    @staticmethod
    def _report() -> bytes:
        from tests.kb_eval import pdf
        page = pdf.Page()
        y = page.paragraph(50, 60, "Sales by region. Figures in thousands.")
        y = page.table(50, y + 6, [["Region", "Q3 2026"], ["UK and Ireland", "2,369"], ["Benelux", "1,534"]], [150, 80])
        page.paragraph(50, y, "Prepared by Finance.")
        return pdf.build([page])

    def test_text_and_a_ruled_table_in_reading_order(self):
        md = kb_loaders.pdf_to_markdown(self._report(), max_chars=10_000, max_pages=50)
        assert md == ("--- Page 1 ---\n\nSales by region. Figures in thousands.\n\n"
                      "| Region | Q3 2026 |\n| --- | --- |\n| UK and Ireland | 2,369 |\n| Benelux | 1,534 |\n\n"
                      "Prepared by Finance.")

    def test_a_scan_with_ocr_off_is_refused_as_a_scan(self):
        from tests.kb_eval import pdf
        with pytest.raises(kb_loaders.ScannedDocumentError, match="(?i)no text content"):
            kb_loaders.pdf_to_markdown(pdf.scanned(["Warranty: 24 months"]), max_chars=10_000, max_pages=50)

    def test_a_scan_is_read_by_the_ocr_given(self):
        from tests.kb_eval import pdf
        seen = []

        def ocr(page):
            seen.append(page.page_number)
            return "Warranty: 24 months"
        md = kb_loaders.pdf_to_markdown(pdf.scanned(["Warranty: 24 months"]), max_chars=10_000, max_pages=50, ocr=ocr)
        assert md == "--- Page 1 (text recognised) ---\n\nWarranty: 24 months" and seen == [1]

    def test_text_pages_of_a_partly_scanned_pdf_are_kept_without_ocr(self):
        from pypdf import PdfReader, PdfWriter

        from tests.kb_eval import pdf
        writer = PdfWriter()
        for data in (self._report(), pdf.scanned(["a scanned annex"])):
            for page in PdfReader(io.BytesIO(data)).pages:
                writer.add_page(page)
        out = io.BytesIO()
        writer.write(out)
        md = kb_loaders.pdf_to_markdown(out.getvalue(), max_chars=10_000, max_pages=50)
        assert "| Benelux | 1,534 |" in md and "Page 2" not in md

    def test_only_the_first_pages_are_read(self):
        from tests.kb_eval import pdf
        pages = []
        for i in range(3):
            page = pdf.Page()
            page.paragraph(50, 60, f"Page body number {i + 1} with enough words.")
            pages.append(page)
        md = kb_loaders.pdf_to_markdown(pdf.build(pages), max_chars=10_000, max_pages=2)
        assert "number 2" in md and "number 3" not in md

    @pytest.mark.parametrize("data", [b"", b"not a pdf", b"%PDF-1.4\ngarbage"])
    def test_what_is_not_a_pdf_is_refused(self, data):
        with pytest.raises(DocumentError):
            kb_loaders.pdf_to_markdown(data, max_chars=1000, max_pages=5)
