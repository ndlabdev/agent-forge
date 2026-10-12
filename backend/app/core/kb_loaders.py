"""Loaders for knowledge-base documents that aren't plain text: Word (.docx)
and web pages (.html).

Each loader (a LangChain `BaseLoader`) turns the file into Markdown with its
headings kept, so the document goes through the same structure-aware chunking
as a Markdown upload (core/chunking.py): every chunk knows its section.

- DOCX: headings, list items and tables, in document order (python-docx).
- HTML: split on h1–h3 (LangChain's HTMLHeaderTextSplitter) after dropping
  what isn't the page's content: scripts, styles, navigation, footers, forms.

Loaders read bytes, never run or fetch anything the file refers to, and stop
at `max_chars`.
"""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Iterator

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


class DocumentError(ValueError):
    """The file isn't what its type says, or can't be read safely."""


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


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
                rows = [[_cell(cell.text) for cell in row.cells] for row in item.rows]
                if not rows:
                    continue
                lines = ["| " + " | ".join(rows[0]) + " |", "|" + " --- |" * len(rows[0])]
                lines += ["| " + " | ".join(row) + " |" for row in rows[1:]]
                block = "\n".join(lines)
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
                blocks.append(text)
        if title and (not blocks or blocks[0].lstrip("# ") != title):
            blocks.insert(0, title)
        yield Document(page_content=_join(blocks)[: self.max_chars])


def _join(blocks: list[str]) -> str:
    return "\n\n".join(blocks)


_LOADERS: dict[str, type[BaseLoader]] = {DOCX_TYPE: DocxMarkdownLoader, HTML_TYPE: HtmlMarkdownLoader}


def to_markdown(data: bytes, content_type: str, *, max_chars: int) -> str:
    """The document as Markdown (chunk it as "text/markdown")."""
    loader = _LOADERS[content_type](data, max_chars=max_chars)
    return "\n\n".join(doc.page_content for doc in loader.lazy_load())
