"""Source registry and citations for retrieved knowledge.

Every passage retrieved during a run — pre-retrieved into the first message or
returned by the `search_knowledge` tool — gets a stable id (S1, S2, …). The
model is asked to cite with `[S1]`; that works on every provider. On Claude the
tool results are additionally sent as search_result content blocks, which give
native citations (`search_result_location`) that are merged in as well.

The registry is part of the run's resumable state (see run_state), so ids
stay stable across an approval pause.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

_SECTION_RE = re.compile(r"^Section: (.+?)\.(?:\s|$)")
_BRACKET_RE = re.compile(r"\[([^\[\]]{1,80})\]")
_ID_RE = re.compile(r"\bS(\d{1,4})\b")
_MAX_SOURCE_CHARS = 1_500

CITATION_INSTRUCTION = (
    "When you use information from a source, cite it inline with its id in square "
    "brackets, e.g. [S1] or [S1, S3]. Only cite sources you actually used."
)


@dataclass
class Source:
    id: str
    title: str
    content: str
    filename: str | None = None
    section: str | None = None
    kb_id: str | None = None
    doc_id: str | None = None
    chunk_id: str | None = None
    chunk_index: int | None = None
    # Web sources (Deep Research): the page URL; KB sources leave it None.
    url: str | None = None


def _section(context: str | None) -> str | None:
    match = _SECTION_RE.match(context or "")
    return match.group(1) if match else None


class SourceRegistry:
    def __init__(self) -> None:
        self._sources: list[Source] = []
        self._by_chunk: dict[str, Source] = {}

    def __len__(self) -> int:
        return len(self._sources)

    def add_chunk(self, chunk: Any) -> Source:
        """Register a kb.RetrievedChunk; the same chunk keeps its id."""
        meta = chunk.metadata
        chunk_id = meta.get("chunk_id")
        if chunk_id and chunk_id in self._by_chunk:
            return self._by_chunk[chunk_id]
        section = _section(meta.get("context"))
        filename = meta.get("filename")
        title = " › ".join(p for p in (filename, section) if p) or "Knowledge base"
        source = Source(
            id=f"S{len(self._sources) + 1}",
            title=title[:300],
            content=chunk.content[:_MAX_SOURCE_CHARS],
            filename=filename,
            section=section,
            kb_id=meta.get("kb_id"),
            doc_id=meta.get("doc_id"),
            chunk_id=chunk_id,
            chunk_index=meta.get("chunk_index"),
        )
        self._sources.append(source)
        if chunk_id:
            self._by_chunk[chunk_id] = source
        return source

    def add_web(self, url: str, title: str, content: str, key: str | None = None) -> Source:
        """Register a web page; the same page (by *key*, default the URL)
        keeps its id."""
        key = f"url:{key or url}"
        if key in self._by_chunk:
            return self._by_chunk[key]
        source = Source(
            id=f"S{len(self._sources) + 1}",
            title=(title or url)[:300],
            content=content[:_MAX_SOURCE_CHARS],
            url=url,
            chunk_id=key,
        )
        self._sources.append(source)
        self._by_chunk[key] = source
        return source

    def all(self) -> list[Source]:
        return list(self._sources)

    def get(self, source_id: str) -> Source | None:
        try:
            return self._sources[int(source_id.lstrip("S")) - 1]
        except (ValueError, IndexError):
            return None

    def cited(self, text: str, extra_ids: list[str] | None = None) -> list[Source]:
        """Sources referenced by `[S#]` markers in *text* plus *extra_ids*
        (native citations), in first-citation order, unknown ids ignored."""
        ids: list[str] = []
        for bracket in _BRACKET_RE.findall(text or ""):
            for number in _ID_RE.findall(bracket):
                ids.append(f"S{int(number)}")
        ids.extend(extra_ids or [])
        out: list[Source] = []
        for source_id in ids:
            source = self.get(source_id)
            if source and source not in out:
                out.append(source)
        return out

    def to_state(self) -> list[dict]:
        return [asdict(s) for s in self._sources]

    @classmethod
    def from_state(cls, data: list[dict] | None) -> "SourceRegistry":
        registry = cls()
        for item in data or []:
            source = Source(**item)
            registry._sources.append(source)
            if source.chunk_id:
                registry._by_chunk[source.chunk_id] = source
        return registry


def format_sources(sources: list[Source]) -> str:
    """Provider-neutral text block with source ids and the citation rule."""
    if not sources:
        return ""
    lines = ["<knowledge_base>", CITATION_INSTRUCTION]
    for s in sources:
        lines.append(f'<source id="{s.id}" title="{s.title}">\n{s.content}\n</source>')
    lines.append("</knowledge_base>")
    return "\n".join(lines)


def public_view(source: Source) -> dict:
    """What is stored on the run / shown in the UI (no internal ids leak
    beyond what the owner can already open)."""
    return {
        "id": source.id,
        "title": source.title,
        "filename": source.filename,
        "section": source.section,
        "kb_id": source.kb_id,
        "doc_id": source.doc_id,
        # Which passage of the document: the KB page opens it (View).
        "chunk_index": source.chunk_index,
        "url": source.url,
        "snippet": " ".join(source.content.split())[:300],
    }
