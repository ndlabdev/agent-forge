"""Hybrid retrieval against a real Postgres + pgvector (the SQL can't run on
SQLite). Skipped unless TEST_PG_URL points at an empty database, e.g.

    TEST_PG_URL=postgresql+asyncpg://user:pass@localhost:5432/agentforge_test

The schema is built by running the real Alembic migration chain.
Embeddings and the reranker are faked: vectors are hand-placed so distances
are known.
"""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

PG_URL = os.environ.get("TEST_PG_URL")
pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres + pgvector)"),
    pytest.mark.asyncio,
]

DIMS = 1536


def _vec(*hot: tuple[int, float]) -> list[float]:
    """Unit-ish vector with weight on the given axes (cosine geometry is easy to reason about)."""
    v = [0.0] * DIMS
    for axis, weight in hot:
        v[axis] = weight
    return v


@pytest.fixture(scope="module")
def migrated():
    backend = Path(__file__).resolve().parents[1]
    env = {**os.environ, "DATABASE_URL": PG_URL}
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=backend, env=env, check=True, capture_output=True,
    )
    yield


@pytest_asyncio.fixture()
async def db(migrated):
    engine = create_async_engine(PG_URL)
    async with engine.connect() as conn:
        trans = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint")
        yield session
        await session.close()
        await trans.rollback()
    await engine.dispose()


@pytest.fixture(autouse=True)
def fixed_model(monkeypatch):
    from app.core import embeddings
    monkeypatch.setattr(embeddings, "model_id", lambda: "test/model@1536")


async def _kb_with_doc(db: AsyncSession, chunks: list[tuple[str, list[float]]], *, filename="doc.md"):
    from app.models.kb_chunk import KBChunk
    from app.models.kb_document import KBDocument
    from app.models.knowledge_base import KnowledgeBase
    from app.models.user import User

    user = User(email=f"{uuid.uuid4().hex[:8]}@t.test", name="t", credits=0)
    db.add(user)
    await db.flush()
    kb = KnowledgeBase(user_id=user.id, name="kb")
    db.add(kb)
    await db.flush()
    doc = KBDocument(kb_id=kb.id, user_id=user.id, filename=filename, content_type="text/markdown",
                     size_bytes=1, storage_path="x", status="ready")
    db.add(doc)
    await db.flush()
    for i, (content, vector) in enumerate(chunks):
        db.add(KBChunk(kb_id=kb.id, doc_id=doc.id, chunk_index=i, content=content,
                       embedding=vector, embedding_model="test/model@1536"))
    await db.flush()
    return kb, doc


def _no_rerank(monkeypatch):
    from app.core import rerank

    async def none(query, passages):
        return None
    monkeypatch.setattr(rerank, "rerank", none)


class TestHybridRetrieval:
    async def test_semantic_match(self, db, monkeypatch):
        from app.core import kb
        _no_rerank(monkeypatch)
        k, _ = await _kb_with_doc(db, [
            ("Refunds are issued within 30 days.", _vec((0, 1.0))),
            ("Shipping takes five business days.", _vec((1, 1.0))),
        ])
        hits = await kb.recall_kb(db, [k.id], "money back policy", _vec((0, 1.0)))
        assert [h.content for h in hits] == ["Refunds are issued within 30 days."]

    async def test_exact_code_found_by_keyword_even_if_semantically_far(self, db, monkeypatch):
        from app.core import kb
        from app.core import rerank

        async def keep_all(query, passages):
            return [1.0] * len(passages)
        monkeypatch.setattr(rerank, "rerank", keep_all)
        k, _ = await _kb_with_doc(db, [
            ("Order AF-2291 was cancelled by the customer.", _vec((5, 1.0))),
            ("General ordering guide.", _vec((0, 1.0))),
        ])
        # Query vector points at the generic chunk; only the keyword leg can
        # find the code.
        hits = await kb.recall_kb(db, [k.id], "what happened to AF-2291", _vec((0, 1.0)))
        by_content = {h.content: h for h in hits}
        assert "Order AF-2291 was cancelled by the customer." in by_content
        assert by_content["Order AF-2291 was cancelled by the customer."].metadata["keyword_hit"] is True

    async def test_accent_insensitive_keyword(self, db, monkeypatch):
        from app.core import kb, rerank

        async def keep_all(query, passages):
            return [1.0] * len(passages)
        monkeypatch.setattr(rerank, "rerank", keep_all)
        k, _ = await _kb_with_doc(db, [("Chính sách hoàn tiền trong 30 ngày.", _vec((7, 1.0)))])
        hits = await kb.recall_kb(db, [k.id], "chinh sach hoan tien", _vec((0, 1.0)))
        assert hits and hits[0].metadata["keyword_hit"] is True

    async def test_keyword_hit_kept_when_the_reranker_is_unavailable(self, db, monkeypatch):
        """Prefetch of a small knowledge base, reranker down: the order number
        is far in meaning but matched by its words, so it still comes back."""
        from app.core import kb
        _no_rerank(monkeypatch)
        k, _ = await _kb_with_doc(db, [
            ("Order AF-2291 was cancelled by the customer.", _vec((5, 1.0))),
            ("General ordering guide.", _vec((0, 1.0))),
        ])
        hits = await kb.recall_kb(db, [k.id], "what happened to AF-2291", _vec((0, 1.0)))
        assert "Order AF-2291 was cancelled by the customer." in [h.content for h in hits]

    async def test_duplicates_collapsed(self, db, monkeypatch):
        from app.core import kb
        _no_rerank(monkeypatch)
        k, _ = await _kb_with_doc(db, [
            ("Install with npx sv create.", _vec((0, 1.0))),
            ("Install   with npx sv create.", _vec((0, 1.0))),
        ])
        hits = await kb.recall_kb(db, [k.id], "how to install", _vec((0, 1.0)))
        assert len(hits) == 1

    async def test_other_knowledge_bases_excluded(self, db, monkeypatch):
        from app.core import kb
        _no_rerank(monkeypatch)
        mine, _ = await _kb_with_doc(db, [("mine", _vec((0, 1.0)))])
        await _kb_with_doc(db, [("theirs", _vec((0, 1.0)))])
        hits = await kb.recall_kb(db, [mine.id], "x", _vec((0, 1.0)))
        assert [h.content for h in hits] == ["mine"]

    async def test_reranker_scores_order_and_threshold(self, db, monkeypatch):
        from app.core import kb, rerank
        k, _ = await _kb_with_doc(db, [
            ("alpha passage", _vec((0, 1.0))),
            ("beta passage", _vec((0, 0.9), (1, 0.1))),
            ("gamma passage", _vec((0, 0.8), (2, 0.2))),
        ])

        async def scores(query, passages):
            table = {"alpha passage": 0.2, "beta passage": 0.9, "gamma passage": 0.6}
            return [table[p.removeprefix("Document: doc.md\n\n")] for p in passages]
        monkeypatch.setattr(rerank, "rerank", scores)
        # The model's own search (origin "tool") is always reranked; prefetch
        # of a knowledge base this small goes by distance (test_ttft.py).
        hits = await kb.recall_kb(db, [k.id], "q", _vec((0, 1.0)), origin="tool")
        # alpha is nearest by vector but the reranker judges it irrelevant.
        assert [h.content for h in hits] == ["beta passage", "gamma passage"]
        assert hits[0].metadata["relevance"] == 0.9

    async def test_nothing_relevant_returns_nothing(self, db, monkeypatch):
        from app.core import kb, rerank
        k, _ = await _kb_with_doc(db, [("unrelated", _vec((0, 1.0)))])

        async def low(query, passages):
            return [0.1] * len(passages)
        monkeypatch.setattr(rerank, "rerank", low)
        assert await kb.recall_kb(db, [k.id], "q", _vec((0, 1.0)), origin="tool") == []

    async def test_fallback_distance_cutoff_without_reranker(self, db, monkeypatch):
        from app.core import kb
        _no_rerank(monkeypatch)
        k, _ = await _kb_with_doc(db, [
            ("near", _vec((0, 1.0))),
            ("far", _vec((3, 1.0))),  # orthogonal → cosine distance 1.0
        ])
        hits = await kb.recall_kb(db, [k.id], "q", _vec((0, 1.0)))
        assert [h.content for h in hits] == ["near"]

    async def test_stats_and_metrics_record_rerank_fallback(self, db, monkeypatch):
        from app.core import kb
        from app.core.metrics import rag_rerank_total, rag_retrievals_total
        _no_rerank(monkeypatch)
        k, _ = await _kb_with_doc(db, [("near", _vec((0, 1.0))), ("far", _vec((3, 1.0)))])
        fallback_before = rag_rerank_total.labels(outcome="fallback")._value.get()
        hits_before = rag_retrievals_total.labels(origin="tool", outcome="hit")._value.get()
        stats: dict = {}
        hits = await kb.recall_kb(db, [k.id], "q", _vec((0, 1.0)), origin="tool", stats=stats)
        assert stats["candidates"] == 2 and stats["rerank"] == "fallback" and stats["latency_ms"] >= 0
        assert rag_rerank_total.labels(outcome="fallback")._value.get() == fallback_before + 1
        assert rag_retrievals_total.labels(origin="tool", outcome="hit")._value.get() == hits_before + 1
        assert [h.content for h in hits] == ["near"]

    async def test_named_document_pinned_past_relevance_gate(self, db, monkeypatch):
        """'Which school, per NGUYEN_LONG_DANG.pdf?' — the reranker scores the
        CV's chunks low, but the query names the file, so they still come back
        (marked named); unrelated low-scored chunks still don't."""
        from app.core import kb, rerank
        cv, cv_doc = await _kb_with_doc(db, [("Education: Nha Trang University", _vec((3, 1.0)))],
                                        filename="NGUYEN_LONG_DANG.pdf")
        from app.models.kb_chunk import KBChunk
        from app.models.kb_document import KBDocument
        other = KBDocument(kb_id=cv.id, user_id=cv_doc.user_id, filename="handbook.md",
                           content_type="text/markdown", size_bytes=1, storage_path="x", status="ready")
        db.add(other)
        await db.flush()
        db.add(KBChunk(kb_id=cv.id, doc_id=other.id, chunk_index=0, content="Holiday policy",
                       embedding=_vec((0, 1.0)), embedding_model="test/model@1536"))
        await db.flush()

        seen: list[str] = []

        async def low(query, passages):
            seen.extend(passages)
            return [0.2] * len(passages)
        monkeypatch.setattr(rerank, "rerank", low)

        hits = await kb.recall_kb(db, [cv.id], "Học trường nào theo NGUYEN_LONG_DANG.pdf?", _vec((0, 1.0)),
                                  origin="tool")
        assert [h.content for h in hits] == ["Education: Nha Trang University"]
        assert hits[0].metadata["named"] is True
        assert any(p.startswith("Document: NGUYEN_LONG_DANG.pdf") for p in seen)

        assert await kb.recall_kb(db, [cv.id], "which school?", _vec((0, 1.0)), origin="tool") == []

    async def test_other_embedding_model_ignored(self, db, monkeypatch):
        from app.core import kb, embeddings
        _no_rerank(monkeypatch)
        k, _ = await _kb_with_doc(db, [("stale vector", _vec((0, 1.0)))])
        monkeypatch.setattr(embeddings, "model_id", lambda: "other/model@1536")
        assert await kb.recall_kb(db, [k.id], "q", _vec((0, 1.0))) == []


class TestStorage:
    async def test_document_delete_cascades_chunks(self, db):
        from app.models.kb_chunk import KBChunk
        k, doc = await _kb_with_doc(db, [("a", _vec((0, 1.0))), ("b", _vec((1, 1.0)))])
        await db.delete(doc)
        await db.flush()
        left = (await db.execute(select(KBChunk).where(KBChunk.kb_id == k.id))).scalars().all()
        assert left == []

    async def test_soft_deleted_kb_chunks_removed_explicitly(self, db):
        from app.core.kb import delete_kb_chunks
        from app.models.kb_chunk import KBChunk
        k, _ = await _kb_with_doc(db, [("a", _vec((0, 1.0)))])
        await delete_kb_chunks(db, k.id)
        assert (await db.execute(select(KBChunk).where(KBChunk.kb_id == k.id))).first() is None

    async def test_search_tsv_generated_with_context(self, db):
        k, doc = await _kb_with_doc(db, [("body text", _vec((0, 1.0)))])
        await db.execute(text("UPDATE kb_chunks SET context = 'Section: Hoàn tiền.' WHERE doc_id = :d"), {"d": doc.id})
        tsv = (await db.execute(text("SELECT search_tsv::text FROM kb_chunks WHERE doc_id = :d"), {"d": doc.id})).scalar()
        assert "'hoan'" in tsv and "'body'" in tsv


class TestRejected:
    async def test_left_out_passages_come_back_best_first_when_asked(self, db, monkeypatch):
        from app.core import kb, rerank
        k, _ = await _kb_with_doc(db, [
            ("alpha passage", _vec((0, 1.0))),
            ("beta passage", _vec((0, 0.9), (1, 0.1))),
            ("gamma passage", _vec((0, 0.8), (2, 0.2))),
        ])

        async def scores(query, passages):
            table = {"alpha passage": 0.2, "beta passage": 0.9, "gamma passage": 0.3}
            return [table[p.removeprefix("Document: doc.md\n\n")] for p in passages]
        monkeypatch.setattr(rerank, "rerank", scores)
        rejected: list = []
        hits = await kb.recall_kb(db, [k.id], "q", _vec((0, 1.0)), origin="try", rejected=rejected)
        assert [h.content for h in hits] == ["beta passage"]
        assert [(r.content, r.metadata["relevance"]) for r in rejected] == [("gamma passage", 0.3), ("alpha passage", 0.2)]
        # not asked: the same result
        assert [h.content for h in await kb.recall_kb(db, [k.id], "q", _vec((0, 1.0)), origin="try")] == ["beta passage"]

    async def test_without_a_reranker_the_far_ones_are_left_out(self, db, monkeypatch):
        from app.core import kb
        _no_rerank(monkeypatch)
        k, _ = await _kb_with_doc(db, [("near", _vec((0, 1.0))), ("far", _vec((3, 1.0)))])
        rejected: list = []
        hits = await kb.recall_kb(db, [k.id], "zzz", _vec((0, 1.0)), origin="try", rejected=rejected)
        assert [h.content for h in hits] == ["near"]
        assert [r.content for r in rejected] == ["far"] and rejected[0].metadata["relevance"] is None
