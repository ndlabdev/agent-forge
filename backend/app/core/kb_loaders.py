"""Loaders for knowledge-base documents that aren't plain text: Word (.docx),
web pages (.html) and PDFs.

Each loader (a LangChain `BaseLoader`) turns the file into Markdown with its
headings and tables kept, so the document goes through the same
structure-aware chunking as a Markdown upload (core/chunking.py): every chunk
knows its section, and a table is split by rows with its header repeated.

- DOCX: headings, list items and tables, in document order (python-docx).
- HTML: split on h1–h3 (LangChain's HTMLHeaderTextSplitter) after dropping
  what isn't the page's content: scripts, styles, navigation, footers, forms.
  Tables become Markdown tables.
- PDF: text in reading order, ruled tables as Markdown tables (pdfplumber).
  A page with no text layer (a scan) is read by OCR when it's on
  (core/kb_ocr.py); a PDF that is only scans, with OCR off, is refused as such.

Loaders read bytes, never run or fetch anything the file refers to, and stop
at `max_chars`.
"""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Callable, Iterator
from typing import Any

from langchain_core.document_loaders import BaseLoader
from langchain_core.documents import Document

from app.schemas.knowledge_base import DOCX_TYPE, HTML_TYPE

# A .docx is a zip: refuse one that unpacks to far more than an upload may weigh.
MAX_DOCX_UNPACKED_BYTES = 100 * 1024 * 1024
_HEADING_STYLE = re.compile(r"^heading (\d)$", re.IGNORECASE)
_NOT_CONTENT = ("script", "style", "noscript", "template", "nav", "header", "footer", "aside", "form", "svg")
# Inline markup: unwrapped first, or the splitter puts "<b>word</b>" on a line
# of its own and breaks the sentence around it.
_INLINE = ("a", "abbr", "b", "bdi", "cite", "code", "del", "em", "i", "ins", "kbd", "mark", "q", "s", "samp",
           "small", "span", "strong", "sub", "sup", "time", "u", "var")
_HEADERS = [("h1", "h1"), ("h2", "h2"), ("h3", "h3")]
# Where a table stood while the page is split by heading (it's put back after).
_TABLE_MARK = "kbtablemark{}x"
_TABLE_MARK_RE = re.compile(r"kbtablemark(\d+)x")
# A page with fewer characters than this has no text layer (a scan).
_MIN_PAGE_TEXT = 20


class DocumentError(ValueError):
    """The file isn't what its type says, or can't be read safely."""


class ScannedDocumentError(DocumentError):
    """A PDF of scans only, and OCR is off: there is no text to read."""

    def __init__(self) -> None:
        super().__init__("No text content in this PDF: it is a scan, and text recognition (OCR) is off")


def _cell(text: str | None) -> str:
    return " ".join((text or "").split()).replace("|", "\\|")


def _md_table(rows: list[list[str]]) -> str:
    """Rows of cell texts (the first is the header) as a Markdown table;
    short rows are padded so every row has the header's columns."""
    width = max(len(r) for r in rows)
    rows = [[_cell(c) for c in r] + [""] * (width - len(r)) for r in rows]
    lines = ["| " + " | ".join(rows[0]) + " |", "|" + " --- |" * width]
    lines += ["| " + " | ".join(row) + " |" for row in rows[1:]]
    return "\n".join(lines)


class DocxMarkdownLoader(BaseLoader):
    def __init__(self, data: bytes, *, max_chars: int) -> None:
        self.data = data
        self.max_chars = max_chars

    def lazy_load(self) -> Iterator[Document]:
        import docx
        from docx.table import Table

        try:
            with zipfile.ZipFile(io.BytesIO(self.data)) as archive:
                if "word/document.xml" not in archive.namelist():
                    raise DocumentError("Not a Word document")
                if sum(info.file_size for info in archive.infolist()) > MAX_DOCX_UNPACKED_BYTES:
                    raise DocumentError("The Word document is too large when unpacked")
            document = docx.Document(io.BytesIO(self.data))
        except DocumentError:
            raise
        except Exception as exc:
            raise DocumentError("The Word document could not be opened") from exc

        blocks: list[str] = []
        size = 0
        for item in document.iter_inner_content():
            if isinstance(item, Table):
                rows = [[cell.text for cell in row.cells] for row in item.rows]
                if not rows:
                    continue
                block = _md_table(rows)
            else:
                text = item.text.strip()
                if not text:
                    continue
                style = (item.style.name if item.style is not None else "") or ""
                heading = _HEADING_STYLE.match(style)
                if heading:
                    block = "#" * int(heading.group(1)) + " " + text
                elif style.lower() == "title":
                    block = "# " + text
                elif style.lower().startswith("list"):
                    block = "- " + text
                else:
                    block = text
            blocks.append(block)
            size += len(block)
            if size >= self.max_chars:
                break
        yield Document(page_content=_join(blocks)[: self.max_chars])


class HtmlMarkdownLoader(BaseLoader):
    def __init__(self, data: bytes, *, max_chars: int) -> None:
        self.data = data
        self.max_chars = max_chars

    def lazy_load(self) -> Iterator[Document]:
        from bs4 import BeautifulSoup
        from langchain_text_splitters import HTMLHeaderTextSplitter

        soup = BeautifulSoup(self.data, "lxml")  # from bytes: the page's own charset is honoured
        for tag in soup(_NOT_CONTENT):
            tag.decompose()
        for tag in soup(_INLINE):
            tag.unwrap()
        tables = _take_tables(soup)
        soup.smooth()
        title = soup.title.get_text(strip=True) if soup.title else ""

        blocks: list[str] = []
        path: list[str] = []
        for part in HTMLHeaderTextSplitter(headers_to_split_on=_HEADERS).split_text(str(soup)):
            here = [part.metadata[name] for name, _ in _HEADERS if name in part.metadata]
            if here != path:
                common = 0
                while common < min(len(here), len(path)) and here[common] == path[common]:
                    common += 1
                blocks += ["#" * (level + 1) + " " + here[level] for level in range(common, len(here))]
                path = here
            text = "\n".join(line.strip() for line in part.page_content.splitlines() if line.strip())
            if text and not (here and text == here[-1]):  # the heading element itself
                blocks.extend(_put_tables_back(text, tables))
        if title and (not blocks or blocks[0].lstrip("# ") != title):
            blocks.insert(0, title)
        yield Document(page_content=_join(blocks)[: self.max_chars])


def _take_tables(soup) -> list[str]:
    """Each outermost <table> as Markdown, replaced in the page by a mark
    (the splitter would put every cell on a line of its own)."""
    tables: list[str] = []
    for table in soup.find_all("table"):
        if table.find_parent("table") is not None:
            continue  # inside another table: part of that one's cell text
        rows = []
        for tr in table.find_all("tr"):
            if tr.find_parent("table") is not table:
                continue
            row: list[str] = []
            for cell in tr.find_all(["th", "td"], recursive=False):
                text = cell.get_text(" ", strip=True)
                try:
                    span = max(1, min(int(cell.get("colspan", 1)), 50))
                except (TypeError, ValueError):
                    span = 1
                row += [text] + [""] * (span - 1)
            if any(c for c in row):
                rows.append(row)
        mark = soup.new_tag("p")
        if rows and (len(rows) > 1 or len(rows[0]) > 1):
            mark.string = _TABLE_MARK.format(len(tables))
            tables.append(_md_table(rows))
        else:
            mark.string = " ".join(rows[0]) if rows else ""
        table.replace_with(mark)
    return tables


def _put_tables_back(text: str, tables: list[str]) -> list[str]:
    """A section's text as blocks, each table mark replaced by its table."""
    blocks: list[str] = []
    prose: list[str] = []
    for line in text.splitlines():
        found = _TABLE_MARK_RE.fullmatch(line.strip())
        if found and int(found.group(1)) < len(tables):
            if prose:
                blocks.append("\n".join(prose))
                prose = []
            blocks.append(tables[int(found.group(1))])
        else:
            prose.append(_TABLE_MARK_RE.sub("", line))
    if prose:
        blocks.append("\n".join(prose))
    return [b for b in blocks if b.strip()]


class PdfMarkdownLoader(BaseLoader):
    """Pages in order: the text outside tables by its position on the page,
    each ruled table (≥ 2 rows and 2 columns) as a Markdown table where it
    stands. *ocr*: reads a page without a text layer (None: such a page is skipped)."""

    def __init__(self, data: bytes, *, max_chars: int, max_pages: int,
                 ocr: Callable[[Any], str | None] | None = None) -> None:
        self.data = data
        self.max_chars = max_chars
        self.max_pages = max_pages
        self.ocr = ocr

    def lazy_load(self) -> Iterator[Document]:
        import pdfplumber

        try:
            pdf = pdfplumber.open(io.BytesIO(self.data))
        except Exception as exc:
            raise DocumentError("Could not extract text from PDF: the file could not be opened") from exc
        blocks: list[str] = []
        size = 0
        scanned = 0
        with pdf:
            for number, page in enumerate(pdf.pages[: self.max_pages], start=1):
                try:
                    page_blocks = _pdf_page(page)
                except Exception:
                    # A page pdfplumber can't lay out: its plain text, as before.
                    page_blocks = [t] if (t := (page.extract_text() or "").strip()) else []
                if sum(len(b) for b in page_blocks) < _MIN_PAGE_TEXT and page.images:
                    scanned += 1
                    recognised = self.ocr(page) if self.ocr is not None else None
                    page_blocks = [recognised] if recognised else []
                    heading = f"--- Page {number} (text recognised) ---"
                else:
                    heading = f"--- Page {number} ---"
                page.close()  # frees the page's parsed objects (large PDFs)
                if not page_blocks:
                    continue
                blocks += [heading, *page_blocks]
                size += sum(len(b) for b in page_blocks)
                if size >= self.max_chars:
                    break
        if not blocks and scanned and self.ocr is None:
            raise ScannedDocumentError()
        yield Document(page_content=_join(blocks)[: self.max_chars], metadata={"scanned_pages": scanned})


def _pdf_page(page) -> list[str]:
    """One page's blocks top to bottom: paragraphs and tables."""
    found = [t for t in page.find_tables() if _real_table(t)]
    items: list[tuple[float, str]] = []
    rest = page
    for table in found:
        items.append((table.bbox[1], _md_table([[c or "" for c in row] for row in table.extract()])))
        rest = rest.outside_bbox(table.bbox)
    lines = rest.extract_text_lines(return_chars=False)
    paragraph: list[str] = []
    last_bottom: float | None = None
    top = 0.0
    for line in lines:
        gap = None if last_bottom is None else line["top"] - last_bottom
        height = line["bottom"] - line["top"]
        # A gap taller than a line ends the paragraph; so does a table between.
        if paragraph and (gap is not None and gap > height * 0.9 or any(last_bottom <= t < line["top"] for t, _ in items)):
            items.append((top, "\n".join(paragraph)))
            paragraph = []
        if not paragraph:
            top = line["top"]
        paragraph.append(line["text"].strip())
        last_bottom = line["bottom"]
    if paragraph:
        items.append((top, "\n".join(paragraph)))
    return [text for _, text in sorted(items, key=lambda item: item[0]) if text.strip()]


def _real_table(table) -> bool:
    rows = table.extract()
    return len(rows) >= 2 and max(len(r) for r in rows) >= 2 and sum(1 for r in rows for c in r if c) >= 4


def _join(blocks: list[str]) -> str:
    return "\n\n".join(blocks)


_LOADERS: dict[str, type[BaseLoader]] = {DOCX_TYPE: DocxMarkdownLoader, HTML_TYPE: HtmlMarkdownLoader}


def to_markdown(data: bytes, content_type: str, *, max_chars: int) -> str:
    """The document as Markdown (chunk it as "text/markdown")."""
    loader = _LOADERS[content_type](data, max_chars=max_chars)
    return "\n\n".join(doc.page_content for doc in loader.lazy_load())


def pdf_to_markdown(data: bytes, *, max_chars: int, max_pages: int,
                    ocr: Callable[[Any], str | None] | None = None) -> str:
    """A PDF's text and tables as Markdown-ish text (chunk it as "text/plain":
    a PDF's lines aren't headings). Raises ScannedDocumentError for a PDF of
    scans only when *ocr* is None."""
    loader = PdfMarkdownLoader(data, max_chars=max_chars, max_pages=max_pages, ocr=ocr)
    return "\n\n".join(doc.page_content for doc in loader.lazy_load())
