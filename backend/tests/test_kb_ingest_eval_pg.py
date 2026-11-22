"""Ingestion eval: does retrieval still find the answer, per document format?

Each document of tests/kb_eval/corpus.py is uploaded through the API into one
knowledge base, processed by the real worker (_process_kb_document: reading,
structure-aware chunking, storing) and searched with the real hybrid
retrieval (Postgres full-text + pgvector, core/kb.recall_kb) — what an agent
gets before answering, top 5.

Deterministic: embeddings are a bag of words hashed into the vector (no
provider, the same every run) and there is no reranker (the cutoff falls back
to distance and keyword matches). What this measures is the ingestion — that
the answer ends up whole in a passage that can be found, with its table
headers — not the embedding model. Run with -s for the report.

Skipped unless TEST_PG_URL (needs Postgres + pgvector).
"""

from __future__ import annotations

import hashlib
import math
import re
import shutil
from collections import defaultdict

import pytest

from tests.kb_eval.corpus import Case, Document, corpus
from tests.test_org_kb_pg import quiet  # noqa: F401 — fixture
from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres + pgvector)"),
    pytest.mark.asyncio,
]

DIMS = 1536
TOP_K = 5
_STOP = frozenset("a an and are as at be by do does for from how i in is it of on or the to what which "
                  "when who why with within my get".split())


def _lexical(text: str) -> list[float]:
    v = [0.0] * DIMS
    for tok in re.findall(r"[a-z0-9]+", text.lower()):
        if tok not in _STOP:
            v[int(hashlib.sha1(tok.encode()).hexdigest(), 16) % DIMS] += 1.0
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / norm for x in v]


@pytest.fixture
def offline_rag(monkeypatch):
    from app.core import embeddings, rerank
    from app.workers import tasks
    monkeypatch.setattr(embeddings, "model_id", lambda: "eval/lexical@1536")

    async def embed(texts, kind, titles=None):
        return [_lexical(t) for t in texts]

    async def embed_query(text):
        return _lexical(text)

    async def no_rerank(_q, _passages):
        return None

    async def no_context(_text, chunks, title=None):
        return [None] * len(chunks)
    monkeypatch.setattr(embeddings, "embed", embed)
    monkeypatch.setattr(embeddings, "embed_query", embed_query)
    monkeypatch.setattr(rerank, "rerank", no_rerank)
    monkeypatch.setattr(tasks.kb_ingest, "contextualize", no_context)


async def _ingest(w: World, docs: list[Document]) -> tuple[str, dict[str, dict]]:  # noqa: F811
    """One knowledge base with *docs*, each processed by the worker."""
    from app.models.kb_document import KBDocument
    from app.workers import tasks
    w.as_user(0)
    r = await w.client.post("/api/v1/knowledge-bases", json={"name": "Company docs"})
    assert r.status_code == 201, r.text
    kb_id = r.json()["data"]["id"]
    outcome: dict[str, dict] = {}
    for d in docs:
        r = await w.client.post(f"/api/v1/knowledge-bases/{kb_id}/documents",
                                files={"file": (d.filename, d.data, d.content_type)})
        assert r.status_code == 201, f"{d.filename}: {r.text}"
        doc_id = r.json()["data"]["id"]
        await tasks.kb_ingest._process_kb_document(doc_id)
        async with w.factory() as db:
            row = await db.get(KBDocument, doc_id)
            outcome[d.filename] = {"status": row.status, "chunks": row.chunk_count, "error": row.error_message}
    return kb_id, outcome


def _splits(line: str) -> list[list[str]]:
    """A line's cells, each way a line can show them apart: Markdown pipes,
    tabs, runs of two or more spaces, CSV commas. "Benelux 1,274 1,402" shows
    none — which number is in which column can't be told."""
    import csv
    text = line.strip()
    ways = []
    if text.startswith("|") and text.endswith("|"):
        ways.append([c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", text)[1:-1]])
    if "\t" in text:
        ways.append([c.strip() for c in text.split("\t")])
    ways.append([c.strip() for c in re.split(r"\s{2,}", text)])
    ways.append([c.strip() for c in next(csv.reader([text]))] if text else [])
    return ways


def _has_row(passage: str, cells: tuple[str, ...]) -> bool:
    return any(list(cells) in _splits(line) for line in passage.splitlines())


def _judge(case: Case, passages: list[str]) -> dict:
    found = next((i for i, p in enumerate(passages) if all(e in p for e in case.expect)), None)
    table_ok = None
    if case.row:
        table_ok = any(_has_row(p, case.row) and _has_row(p, case.header) for p in passages)
    return {"hit": found is not None, "rank": None if found is None else found + 1, "table_ok": table_ok}


async def _ask(w: World, kb_id: str, case: Case) -> dict:  # noqa: F811
    from app.core import embeddings, kb
    async with w.factory() as db:
        hits = await kb.recall_kb(db, [kb_id], case.question, await embeddings.embed_query(case.question),
                                  n=TOP_K, origin="prefetch")
    return _judge(case, [h.content for h in hits])


def _report(rows: list[tuple[Document, Case, dict]], outcome: dict[str, dict]) -> str:
    by_fmt: dict[str, list[dict]] = defaultdict(list)
    lines = ["", f"{'format':<12} {'document':<26} {'status':<8} {'chunks':>6}  question → hit@{TOP_K} (rank) · table"]
    for d, case, res in rows:
        by_fmt[d.fmt].append(res)
        o = outcome[d.filename]
        table = "" if res["table_ok"] is None else (" · row + header" if res["table_ok"] else " · TABLE LOST")
        lines.append(f"{d.fmt:<12} {d.filename:<26} {o['status']:<8} {o['chunks'] or 0:>6}  "
                     f"{case.question[:58]:<58} → {'yes' if res['hit'] else 'NO '} ({res['rank'] or '-'}){table}")
    lines.append("")
    for fmt, results in by_fmt.items():
        hits = sum(r["hit"] for r in results)
        tables = [r["table_ok"] for r in results if r["table_ok"] is not None]
        lines.append(f"{fmt:<12} hit@{TOP_K} {hits}/{len(results)}"
                     + (f" · table rows readable {sum(tables)}/{len(tables)}" if tables else ""))
    return "\n".join(lines)


def _ocr_available() -> bool:
    from app.config import get_settings
    return bool(shutil.which(get_settings().KB_OCR_TESSERACT_CMD or "tesseract"))


async def test_retrieval_finds_the_answer_in_every_format(w, quiet, offline_rag, monkeypatch):  # noqa: F811
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "KB_OCR_ENABLED", False)
    docs = [d for d in corpus() if not d.needs_ocr]
    kb_id, outcome = await _ingest(w, docs)
    rows = [(d, c, await _ask(w, kb_id, c)) for d in docs for c in d.cases]
    print(_report(rows, outcome))
    assert all(o["status"] == "ready" for o in outcome.values()), outcome
    failed = [(c.question, r) for _d, c, r in rows if not r["hit"] or r["table_ok"] is False]
    assert not failed, failed


async def test_a_scan_is_read_by_ocr_when_it_is_on(w, quiet, offline_rag, monkeypatch):  # noqa: F811
    if not _ocr_available():
        pytest.skip("Tesseract is not installed here (the worker image has it): the scanned-PDF eval needs it")
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "KB_OCR_ENABLED", True)
    docs = [d for d in corpus() if d.needs_ocr]
    kb_id, outcome = await _ingest(w, docs)
    rows = [(d, c, await _ask(w, kb_id, c)) for d in docs for c in d.cases]
    print(_report(rows, outcome))
    assert all(o["status"] == "ready" for o in outcome.values()), outcome
    assert all(r["hit"] for _d, _c, r in rows), rows


async def test_a_scan_without_ocr_fails_saying_so_instead_of_storing_nothing_useful(w, quiet, offline_rag, monkeypatch):  # noqa: F811
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "KB_OCR_ENABLED", False)
    docs = [d for d in corpus() if d.needs_ocr]
    _kb_id, outcome = await _ingest(w, docs)
    o = outcome[docs[0].filename]
    assert o["status"] == "error" and not o["chunks"], o
    assert "scan" in (o["error"] or "").lower(), o


async def test_a_scan_goes_through_ocr_into_retrieval_with_a_stand_in_engine(w, quiet, offline_rag, monkeypatch):  # noqa: F811
    """The worker's path for a scan — OCR on, the recognised text chunked,
    stored and found — with an engine that "recognises" the page's known
    text, so it runs where Tesseract isn't installed. Recognition quality is
    test_a_scan_is_read_by_ocr_when_it_is_on's (the real Tesseract)."""
    from app.core import kb_ocr
    from tests.kb_eval.corpus import WARRANTY_LINES
    pages: list[int] = []

    def stand_in():
        def read(page):
            pages.append(page.page_number)
            return "\n".join(WARRANTY_LINES)
        return read
    monkeypatch.setattr(kb_ocr, "engine", stand_in)
    docs = [d for d in corpus() if d.needs_ocr]
    kb_id, outcome = await _ingest(w, docs)
    rows = [(d, c, await _ask(w, kb_id, c)) for d in docs for c in d.cases]
    print(_report(rows, outcome))
    assert pages == [1] and all(o["status"] == "ready" for o in outcome.values()), outcome
    assert all(r["hit"] for _d, _c, r in rows), rows
