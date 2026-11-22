"""Structure-aware chunking for knowledge-base documents.

Splitting on fixed character windows cuts sections, tables and code blocks in
half and loses where a passage sits in the document. Here:

- Markdown is split by heading; every chunk records its heading path
  ("Install > Options"), and fenced code blocks are never split.
- CSV is packed by rows, each chunk repeating the header row so the columns
  stay interpretable on their own.
- A Markdown table (from a Word document, a web page, a PDF, or written so)
  is never cut inside a row: a table longer than a chunk is split by rows,
  and every piece repeats the header row.
- Other text (incl. extracted PDF text) is packed by paragraph, then sentence.

Chunks target ~1,500 characters (≈ 375 tokens): small enough to retrieve
precisely, large enough to stand alone. Consecutive chunks of a section share
their boundary paragraph when it is short (overlap) so an answer that straddles
the boundary is still found.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MAX_CHARS = 1_500
_OVERLAP_MAX_CHARS = 300

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE = re.compile(r"^\s*(```|~~~)")
_SENTENCE_END = re.compile(r"(?<=[.!?。])\s+")
_TABLE_LINE = re.compile(r"^\s*\|")
_TABLE_SEPARATOR = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")


@dataclass(frozen=True)
class Chunk:
    text: str
    # Heading path for markdown ("Guide > Install"), None elsewhere.
    section: str | None = None


def chunk_document(text: str, content_type: str = "text/plain", *, max_chars: int = MAX_CHARS) -> list[Chunk]:
    text = (text or "").replace("\r\n", "\n").strip()
    if not text:
        return []
    if content_type == "text/csv":
        return _chunk_csv(text, max_chars)
    if content_type == "text/markdown" or _looks_like_markdown(text):
        return _chunk_markdown(text, max_chars)
    return [Chunk(t) for t in _pack(_paragraphs(text), max_chars)]


# ── Markdown ─────────────────────────────────────────────────


def _looks_like_markdown(text: str) -> bool:
    return sum(1 for line in text.splitlines()[:200] if _HEADING.match(line)) >= 2


def _chunk_markdown(text: str, max_chars: int) -> list[Chunk]:
    chunks: list[Chunk] = []
    path: list[tuple[int, str]] = []  # (level, title)
    body: list[str] = []

    def flush() -> None:
        section = " > ".join(t for _, t in path) or None
        for packed in _pack(_paragraphs("\n".join(body)), max_chars):
            chunks.append(Chunk(packed, section))
        body.clear()

    in_fence = False
    for line in text.splitlines():
        if _FENCE.match(line):
            in_fence = not in_fence
        heading = None if in_fence else _HEADING.match(line)
        if heading:
            flush()
            level, title = len(heading.group(1)), heading.group(2).strip()
            while path and path[-1][0] >= level:
                path.pop()
            path.append((level, title))
            continue
        body.append(line)
    flush()
    return chunks


# ── CSV ──────────────────────────────────────────────────────


def _chunk_csv(text: str, max_chars: int) -> list[Chunk]:
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return []
    header, rows = lines[0], lines[1:]
    if not rows:
        return [Chunk(header[:max_chars])]
    chunks: list[Chunk] = []
    current: list[str] = []
    size = len(header)
    for row in rows:
        if current and size + len(row) + 1 > max_chars:
            chunks.append(Chunk("\n".join([header, *current])))
            current, size = [], len(header)
        current.append(row[: max_chars - len(header) - 1])
        size += len(row) + 1
    if current:
        chunks.append(Chunk("\n".join([header, *current])))
    return chunks


# ── Generic text ─────────────────────────────────────────────


def _paragraphs(text: str) -> list[str]:
    """Blank-line separated blocks; a fenced code block is one unit, and so
    is a Markdown table (even with no blank line around it)."""
    units: list[str] = []
    current: list[str] = []
    in_fence = False
    in_table = False
    for line in text.splitlines():
        if _FENCE.match(line):
            in_fence = not in_fence
        if not in_fence and not line.strip():
            if current:
                units.append("\n".join(current).strip())
                current = []
            in_table = False
            continue
        table_line = not in_fence and bool(_TABLE_LINE.match(line))
        if current and table_line != in_table:
            units.append("\n".join(current).strip())
            current = []
        in_table = table_line
        current.append(line)
    if current:
        units.append("\n".join(current).strip())
    return [u for u in units if u]


def _is_table(unit: str) -> bool:
    lines = unit.splitlines()
    return len(lines) >= 2 and bool(_TABLE_SEPARATOR.match(lines[1])) and all(_TABLE_LINE.match(x) for x in lines)


def _split_table(unit: str, max_chars: int) -> list[str]:
    """Rows packed into pieces ≤ max_chars, each starting with the header row
    and its separator. A row is never cut (one longer than a piece is a piece
    of its own)."""
    lines = unit.splitlines()
    head = "\n".join(lines[:2])
    pieces: list[str] = []
    rows: list[str] = []
    size = len(head)
    for row in lines[2:]:
        if rows and size + len(row) + 1 > max_chars:
            pieces.append("\n".join([head, *rows]))
            rows, size = [], len(head)
        rows.append(row)
        size += len(row) + 1
    if rows or not pieces:
        pieces.append("\n".join([head, *rows]))
    return pieces


def _split_long(unit: str, max_chars: int) -> list[str]:
    """Split one oversized unit by sentences, then hard-wrap as a last resort
    (a table by rows, repeating its header)."""
    if len(unit) <= max_chars:
        return [unit]
    if _is_table(unit):
        return _split_table(unit, max_chars)
    pieces: list[str] = []
    current = ""
    for sentence in _SENTENCE_END.split(unit):
        if current and len(current) + len(sentence) + 1 > max_chars:
            pieces.append(current)
            current = ""
        current = f"{current} {sentence}".strip()
    if current:
        pieces.append(current)
    out: list[str] = []
    for piece in pieces:
        out.extend(piece[i:i + max_chars] for i in range(0, len(piece), max_chars))
    return [p.strip() for p in out if p.strip()]


def _pack(units: list[str], max_chars: int) -> list[str]:
    """Greedily pack units into chunks ≤ max_chars, carrying a short last unit
    over as overlap."""
    flat: list[str] = []
    for unit in units:
        flat.extend(_split_long(unit, max_chars))

    chunks: list[str] = []
    current: list[str] = []
    size = 0
    for unit in flat:
        if current and size + len(unit) + 2 > max_chars:
            chunks.append("\n\n".join(current))
            tail = current[-1]
            if len(tail) <= _OVERLAP_MAX_CHARS and len(tail) + len(unit) + 2 <= max_chars:
                current, size = [tail], len(tail)
            else:
                current, size = [], 0
        current.append(unit)
        size += len(unit) + 2
    if current:
        chunks.append("\n\n".join(current))
    return chunks
