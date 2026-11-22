"""Knowledge Bases — what the new screens stand on (docs/KNOWLEDGE_BASES_UI_PLAN.md),
on real Postgres: deleting a KB agents use (Q2); trying a search; a
document's passages; processing again and replacing a file; who uses a KB;
counts by status. Skipped unless TEST_PG_URL."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from tests.test_org_kb_pg import quiet  # noqa: F401 — fixture
from tests.test_webhooks_pg import PG_URL, World, migrated, w  # noqa: F401 — fixtures

pytestmark = [
    pytest.mark.skipif(not PG_URL, reason="TEST_PG_URL not set (needs Postgres)"),
    pytest.mark.asyncio,
]


async def _kb(w: World, who: int = 0, share: bool = False, name: str = "Help") -> str:
    w.as_user(who)
    r = await w.client.post("/api/v1/knowledge-bases", json={"name": name, "share_with_org": share})
    assert r.status_code == 201, r.text
    return r.json()["data"]["id"]


async def _attach(w: World, agent_id: str, kb_ids: list[str], who: int = 0) -> None:
    w.as_user(who)
    r = await w.client.put(f"/api/v1/agents/{agent_id}/knowledge-bases", json={"kb_ids": kb_ids})
    assert r.status_code == 200, r.text


async def _named_agent(w: World, owner: int, name: str, org: str | None = None) -> str:
    from sqlalchemy import update

    from app.models.agent import Agent
    aid = await w.agent(owner, org)
    async with w.factory() as db:
        await db.execute(update(Agent).where(Agent.id == aid).values(name=name))
        await db.commit()
    return aid


# ── KB0: deleting a KB agents use ────────────────────────────


async def test_deleting_a_kb_agents_use_is_refused_unless_it_comes_off_them(w):
    from app.models.agent_knowledge_base import AgentKnowledgeBase
    from app.models.knowledge_base import KnowledgeBase
    from app.models.notification import Notification
    org = await w.org(0, [1])
    kb = await _kb(w, 0, share=True)
    a1 = await _named_agent(w, 1, "Member's bot", org)
    a2 = await _named_agent(w, 0, "Owner's bot", org)
    await _attach(w, a1, [kb], 0)
    await _attach(w, a2, [kb], 0)
    w.as_user(0)
    r = await w.client.delete(f"/api/v1/knowledge-bases/{kb}")
    assert r.status_code == 409
    d = r.json()["detail"]
    assert (d["code"], d["agents"], sorted(d["names"])) == ("KB_IN_USE", 2, ["Member's bot", "Owner's bot"])
    async with w.factory() as db:
        assert (await db.get(KnowledgeBase, kb)).is_active is True
    assert (await w.client.delete(f"/api/v1/knowledge-bases/{kb}", params={"detach": "true"})).status_code == 204
    async with w.factory() as db:
        assert (await db.get(KnowledgeBase, kb)).is_active is False
        assert (await db.execute(select(AgentKnowledgeBase).where(AgentKnowledgeBase.kb_id == kb))).all() == []
        told = (await db.execute(select(Notification.user_id, Notification.agent_id).where(
            Notification.event == "kb_removed"))).all()
    # the member who manages their agent hears; the one who deleted it doesn't
    assert told == [(w.users[1].id, a1)]


async def test_a_kb_no_agent_uses_is_deleted_at_once(w):
    kb = await _kb(w, 0)
    w.as_user(0)
    assert (await w.client.delete(f"/api/v1/knowledge-bases/{kb}")).status_code == 204


async def test_a_deleted_agent_doesnt_keep_a_kb_alive(w):
    from sqlalchemy import update

    from app.models.agent import Agent
    kb = await _kb(w, 0)
    aid = await _named_agent(w, 0, "Gone")
    await _attach(w, aid, [kb])
    async with w.factory() as db:
        await db.execute(update(Agent).where(Agent.id == aid).values(is_active=False))
        await db.commit()
    w.as_user(0)
    assert (await w.client.delete(f"/api/v1/knowledge-bases/{kb}")).status_code == 204


# ── KB1: what the new screens read ───────────────────────────

DIMS = 1536


def _vec(axis: int) -> list[float]:
    v = [0.0] * DIMS
    v[axis] = 1.0
    return v


@pytest.fixture
def fake_search(monkeypatch):
    """Embeddings and the reranker faked: the question points at axis 0;
    the reranker scores by a table (missing → 0.1, under the cutoff)."""
    from app.core import embeddings, rerank
    monkeypatch.setattr(embeddings, "model_id", lambda: "test/model@1536")

    async def embed(_q):
        return _vec(0)
    monkeypatch.setattr(embeddings, "embed_query", embed)
    table: dict[str, float] = {}

    async def scores(_q, passages):
        return [next((s for k, s in table.items() if k in p), 0.1) for p in passages]
    monkeypatch.setattr(rerank, "rerank", scores)
    return table


async def _doc(w: World, kb_id: str, owner: int = 0, *, status: str = "ready", size: int = 10,
               chunks: list[tuple[str, int]] = (), path: str = "missing.txt", name: str = "guide.md") -> str:
    from app.models.kb_chunk import KBChunk
    from app.models.kb_document import KBDocument
    from app.models.knowledge_base import KnowledgeBase
    async with w.factory() as db:
        doc = KBDocument(kb_id=kb_id, user_id=w.users[owner].id, filename=name, content_type="text/markdown",
                         size_bytes=size, storage_path=path, status=status,
                         error_message="The embedding service is temporarily unavailable. Please retry processing in a few minutes." if status == "error" else None)
        db.add(doc)
        await db.flush()
        for i, (content, axis) in enumerate(chunks):
            db.add(KBChunk(kb_id=kb_id, doc_id=doc.id, chunk_index=i, content=content,
                           context=f"ctx {i}" if i == 0 else None, embedding=_vec(axis),
                           embedding_model="test/model@1536"))
        if status == "ready":
            kb = await db.get(KnowledgeBase, kb_id)
            kb.total_documents += 1
            kb.total_size_bytes += size
        await db.commit()
        return doc.id


async def _kb_row(w: World, kb_id: str):
    from app.models.knowledge_base import KnowledgeBase
    async with w.factory() as db:
        return await db.get(KnowledgeBase, kb_id)


async def _file(w: World, kb_id: str, name: str = "f.txt", body: bytes = b"hello") -> str:
    """A stored file under the (temporary) uploads folder; its storage path."""
    from pathlib import Path

    from app.config import get_settings
    rel = f"{w.users[0].id}/kb/{kb_id}/{name}"
    p = Path(get_settings().UPLOAD_DIR) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(body)
    return rel


async def test_the_list_and_page_count_documents_by_status_and_the_agents_using_it(w):
    kb = await _kb(w)
    other = await _kb(w, name="Other")
    await _doc(w, kb)
    await _doc(w, kb, status="pending")
    await _doc(w, kb, status="processing")
    await _doc(w, kb, status="error")
    await _attach(w, await _named_agent(w, 0, "Bot"), [kb])
    gone = await _named_agent(w, 0, "Deleted bot")
    await _attach(w, gone, [kb])
    from sqlalchemy import update

    from app.models.agent import Agent
    async with w.factory() as db:  # a deleted agent doesn't use it
        await db.execute(update(Agent).where(Agent.id == gone).values(is_active=False))
        await db.commit()
    w.as_user(0)
    rows = {k["id"]: k for k in (await w.client.get("/api/v1/knowledge-bases")).json()["data"]}
    pick = lambda d: (d["total_documents"], d["documents_processing"], d["documents_failed"], d["used_by"])  # noqa: E731
    assert pick(rows[kb]) == (1, 2, 1, 1)
    assert pick(rows[other]) == (0, 0, 0, 0)
    assert pick((await w.client.get(f"/api/v1/knowledge-bases/{kb}")).json()["data"]) == (1, 2, 1, 1)
    upd = await w.client.put(f"/api/v1/knowledge-bases/{kb}", json={"description": "x"})
    assert pick(upd.json()["data"]) == (1, 2, 1, 1)


async def test_a_failed_document_says_why_in_a_code_the_screen_can_act_on(w):
    kb = await _kb(w)
    await _doc(w, kb, status="error")
    w.as_user(0)
    doc = (await w.client.get(f"/api/v1/knowledge-bases/{kb}/documents")).json()["data"][0]
    assert (doc["status"], doc["error_code"]) == ("error", "temporary")


async def test_who_uses_it_names_only_agents_you_may_use(w):
    org = await w.org(0, [1])
    kb = await _kb(w, 0, share=True)
    mine = await _named_agent(w, 1, "Member bot", org)
    await _attach(w, mine, [kb], 1)
    hidden = await _named_agent(w, 0, "Owner only", org)
    await _attach(w, hidden, [kb], 0)
    w.as_user(1)
    d = (await w.client.get(f"/api/v1/knowledge-bases/{kb}/agents")).json()["data"]
    assert ([a["name"] for a in d["agents"]], d["others"]) == (["Member bot"], 1)
    w.as_user(0)
    d = (await w.client.get(f"/api/v1/knowledge-bases/{kb}/agents")).json()["data"]
    assert (sorted(a["name"] for a in d["agents"]), d["others"]) == (["Member bot", "Owner only"], 0)
    w.as_user(2)
    assert (await w.client.get(f"/api/v1/knowledge-bases/{kb}/agents")).status_code == 404


async def test_try_a_search_returns_what_an_agent_gets_and_what_the_cutoff_left_out(w, fake_search):
    fake_search.update({"Refunds": 0.9, "Shipping": 0.6})
    await w.org(0, [1])
    kb = await _kb(w, 0, share=True)
    await _doc(w, kb, chunks=[("Refunds take 30 days.", 0), ("Shipping takes 5 days.", 0), ("Our office cat.", 1)])
    # a member may try it (Q4) — they can't change it
    w.as_user(1)
    r = await w.client.post(f"/api/v1/knowledge-bases/{kb}/search", json={"query": "  refund?  ", "top_k": 5})
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    assert d["query"] == "refund?"
    assert [x["content"] for x in d["results"]] == ["Refunds take 30 days.", "Shipping takes 5 days."]
    assert d["results"][0]["relevance"] == 0.9 and d["results"][0]["filename"] == "guide.md"
    assert d["results"][0]["context"] == "ctx 0" and d["results"][0]["index"] == 0
    assert [x["content"] for x in d["left_out"]] == ["Our office cat."]
    assert d["candidates"] == 3 and d["rerank"] == "ok"
    # top_k cuts what is kept; the rest are "left out", best first
    d = (await w.client.post(f"/api/v1/knowledge-bases/{kb}/search", json={"query": "q", "top_k": 1})).json()["data"]
    assert [x["content"] for x in d["results"]] == ["Refunds take 30 days."]
    assert [x["content"] for x in d["left_out"]] == ["Shipping takes 5 days.", "Our office cat."]
    # someone outside can't
    w.as_user(2)
    assert (await w.client.post(f"/api/v1/knowledge-bases/{kb}/search", json={"query": "q"})).status_code == 404


async def test_try_a_search_checks_its_input_and_says_when_search_is_down(w, fake_search, monkeypatch):
    from app.core import embeddings
    kb = await _kb(w)
    w.as_user(0)
    for body in ({"query": ""}, {"query": "x" * 501}, {"query": "q", "top_k": 11}, {"query": "q", "top_k": 0}):
        assert (await w.client.post(f"/api/v1/knowledge-bases/{kb}/search", json=body)).status_code == 422

    async def down(_q):
        raise RuntimeError("provider key sk-secret rejected")
    monkeypatch.setattr(embeddings, "embed_query", down)
    r = await w.client.post(f"/api/v1/knowledge-bases/{kb}/search", json={"query": "q"})
    assert r.status_code == 503 and r.json()["detail"]["code"] == "SEARCH_UNAVAILABLE"
    assert "sk-secret" not in r.text


async def test_a_documents_passages_page_in_order_and_filter_by_text(w):
    await w.org(0, [1])
    kb = await _kb(w, 0, share=True)
    doc = await _doc(w, kb, chunks=[(f"part {i} {'refund' if i % 2 else 'ship'}", 0) for i in range(7)])
    other_kb = await _kb(w, 0, name="Else")
    w.as_user(1)  # a member reads them
    url = f"/api/v1/knowledge-bases/{kb}/documents/{doc}/chunks"
    d = (await w.client.get(url, params={"offset": 2, "limit": 3})).json()["data"]
    assert (d["total"], [c["index"] for c in d["items"]]) == (7, [2, 3, 4])
    assert d["embedding_models"] == ["test/model@1536"] and d["with_context"] == 1
    assert d["document"]["id"] == doc
    d = (await w.client.get(url, params={"q": "REFUND"})).json()["data"]
    assert (d["total"], [c["index"] for c in d["items"]]) == (3, [1, 3, 5])
    # LIKE wildcards are text
    assert (await w.client.get(url, params={"q": "%"})).json()["data"]["total"] == 0
    assert (await w.client.get(url, params={"limit": 101})).status_code == 422
    # the document must be in that KB
    w.as_user(0)
    r = await w.client.get(f"/api/v1/knowledge-bases/{other_kb}/documents/{doc}/chunks")
    assert r.status_code == 404


async def test_processing_again_needs_its_file_a_manager_and_a_document_not_busy(w, monkeypatch):
    from app.workers import tasks
    sent: list[str] = []
    monkeypatch.setattr(tasks.process_kb_document_task, "delay", lambda doc_id: sent.append(doc_id))
    await w.org(0, [1])
    kb = await _kb(w, 0, share=True)
    gone = await _doc(w, kb, status="error")
    ok = await _doc(w, kb, size=40, path=await _file(w, kb))
    busy = await _doc(w, kb, status="processing", path=await _file(w, kb, "b.txt"))
    url = f"/api/v1/knowledge-bases/{kb}/documents/{{}}/reprocess"
    w.as_user(1)
    assert (await w.client.post(url.format(ok))).status_code == 403
    w.as_user(0)
    r = await w.client.post(url.format(gone))
    assert r.status_code == 409 and r.json()["detail"]["code"] == "FILE_MISSING"
    r = await w.client.post(url.format(busy))
    assert r.status_code == 409 and r.json()["detail"]["code"] == "DOCUMENT_BUSY"
    assert (await _kb_row(w, kb)).total_documents == 1
    r = await w.client.post(url.format(ok))
    assert r.status_code == 200 and r.json()["data"]["status"] == "pending"
    # it no longer counts until the worker has it ready again
    row = await _kb_row(w, kb)
    assert (row.total_documents, row.total_size_bytes) == (0, 0)
    assert sent == [ok]
    # a path that leaves the uploads folder is not a file it has, even one that exists
    from pathlib import Path

    from sqlalchemy import update

    from app.config import get_settings
    from app.models.kb_document import KBDocument
    outside = Path(get_settings().UPLOAD_DIR).parent / "outside.txt"
    outside.write_bytes(b"not yours")
    async with w.factory() as db:
        await db.execute(update(KBDocument).where(KBDocument.id == gone).values(storage_path="../outside.txt"))
        await db.commit()
    assert (await w.client.post(url.format(gone))).json()["detail"]["code"] == "FILE_MISSING"


async def test_replacing_a_file_keeps_the_document_and_its_passages_until_the_new_ones_are_ready(w, monkeypatch):
    from pathlib import Path

    from app.config import get_settings
    from app.models.kb_chunk import KBChunk
    from app.models.kb_document import KBDocument
    from app.workers import tasks
    sent: list[str] = []
    monkeypatch.setattr(tasks.process_kb_document_task, "delay", lambda doc_id: sent.append(doc_id))
    kb = await _kb(w)
    old_rel = await _file(w, kb, "old.txt")
    doc = await _doc(w, kb, size=5, path=old_rel, chunks=[("old passage", 0)])
    w.as_user(0)
    r = await w.client.put(f"/api/v1/knowledge-bases/{kb}/documents/{doc}",
                           files={"file": ("new guide.md", b"# New\n\nnew text", "text/markdown")})
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    assert (d["id"], d["status"], d["filename"], d["size_bytes"]) == (doc, "pending", "new_guide.md", 15)
    root = Path(get_settings().UPLOAD_DIR)
    async with w.factory() as db:
        row = await db.get(KBDocument, doc)
        assert row.storage_path != old_rel and (root / row.storage_path).read_bytes() == b"# New\n\nnew text"
        assert (await db.execute(select(KBChunk.content).where(KBChunk.doc_id == doc))).scalars().all() == ["old passage"]
    assert not (root / old_rel).exists()
    kbr = await _kb_row(w, kb)
    assert (kbr.total_documents, kbr.total_size_bytes) == (0, 0)
    assert sent == [doc]
    # busy now: replacing again waits
    r = await w.client.put(f"/api/v1/knowledge-bases/{kb}/documents/{doc}",
                           files={"file": ("x.txt", b"x", "text/plain")})
    assert r.status_code == 409


async def test_replacing_checks_the_file_and_counts_the_old_one_out_of_storage(w, monkeypatch):
    from app.api.v1 import knowledge_bases as api
    kb = await _kb(w)
    doc = await _doc(w, kb, size=900_000, path=await _file(w, kb))
    w.as_user(0)
    url = f"/api/v1/knowledge-bases/{kb}/documents/{doc}"
    assert (await w.client.put(url, files={"file": ("x.exe", b"MZ", "application/octet-stream")})).status_code == 422
    assert (await w.client.put(url, files={"file": ("x.txt", b"", "text/plain")})).status_code == 422
    # a plan of 1 MB, nearly full with this one file: a same-size replacement fits

    async def tiny(*_a, **_kw):
        return {**api.KB_TIER_LIMITS["pro"], "max_storage_mb": 1}, \
            [api.KnowledgeBase.user_id == w.users[0].id, api.KnowledgeBase.org_id.is_(None)]
    monkeypatch.setattr(api, "_limits_of", tiny)
    assert (await w.client.put(url, files={"file": ("x.txt", b"y" * 900_000, "text/plain")})).status_code == 200


async def test_a_member_cant_replace_and_a_document_of_another_kb_isnt_found(w):
    await w.org(0, [1])
    kb = await _kb(w, 0, share=True)
    other = await _kb(w, 0, name="Else")
    doc = await _doc(w, kb, path=await _file(w, kb))
    w.as_user(1)
    files = {"file": ("x.txt", b"x", "text/plain")}
    assert (await w.client.put(f"/api/v1/knowledge-bases/{kb}/documents/{doc}", files=files)).status_code == 403
    w.as_user(0)
    assert (await w.client.put(f"/api/v1/knowledge-bases/{other}/documents/{doc}", files=files)).status_code == 404
    assert (await w.client.post(f"/api/v1/knowledge-bases/{other}/documents/{doc}/reprocess")).status_code == 404


@pytest.mark.parametrize("how", ["empty", "raises"])
async def test_a_document_that_fails_processing_has_no_passages(w, monkeypatch, how):
    """One being replaced keeps its old passages while it is processed; if the
    new file fails, they go — a failed document isn't searched."""
    from app.models.kb_chunk import KBChunk
    from app.models.kb_document import KBDocument
    from app.workers import tasks
    monkeypatch.setattr(tasks.infra, "_get_session_factory", lambda: w.factory)

    async def extract(_doc):
        if how == "raises":
            raise TimeoutError("read timed out")
        return "   ", "text"
    monkeypatch.setattr(tasks.kb_ingest, "_extract_kb_text", extract)
    kb = await _kb(w)
    doc = await _doc(w, kb, status="pending", chunks=[("old passage", 0)])
    await tasks.kb_ingest._process_kb_document(doc)
    async with w.factory() as db:
        row = await db.get(KBDocument, doc)
        assert row.status == "error" and row.error_message
        assert (await db.execute(select(KBChunk).where(KBChunk.doc_id == doc))).all() == []


def _fake_processing(monkeypatch, w: World, during=None, text: str = "Refunds take thirty days from the date of purchase."):
    """The worker on fakes: the text is read, split, given no context and
    "stored"; *during* runs while it stores (another run of it, say)."""
    from app.core import kb as kb_core
    from app.models.kb_chunk import KBChunk
    from app.workers import tasks
    monkeypatch.setattr(tasks.infra, "_get_session_factory", lambda: w.factory)

    async def extract(_doc):
        return text, "text/plain"

    async def no_context(_text, chunks, title=None):
        return [None] * len(chunks)

    async def store(db, kb_id, doc_id, texts, title=None, contexts=None):
        from sqlalchemy import delete
        await db.execute(delete(KBChunk).where(KBChunk.doc_id == doc_id))
        for i, t in enumerate(texts):
            db.add(KBChunk(kb_id=kb_id, doc_id=doc_id, chunk_index=i, content=t, embedding=_vec(0),
                           embedding_model="test/model@1536"))
        await db.flush()
        if during:
            await during(doc_id)
        return len(texts)
    monkeypatch.setattr(tasks.kb_ingest, "_extract_kb_text", extract)
    monkeypatch.setattr(tasks.kb_ingest, "contextualize", no_context)
    monkeypatch.setattr(kb_core, "store_chunks", store)


async def test_a_processed_document_is_counted_once_even_if_its_task_comes_twice(w, monkeypatch):
    from app.models.kb_document import KBDocument
    from app.workers import tasks
    _fake_processing(monkeypatch, w)
    kb = await _kb(w)
    doc = await _doc(w, kb, status="pending", size=7)
    await tasks.kb_ingest._process_kb_document(doc)
    await tasks.kb_ingest._process_kb_document(doc)  # delivered again
    row = await _kb_row(w, kb)
    assert (row.total_documents, row.total_size_bytes) == (1, 7)
    async with w.factory() as db:
        d = await db.get(KBDocument, doc)
        assert (d.status, d.chunk_count, d.error_message) == ("ready", 1, None) and d.status_at is not None


async def test_a_run_that_lost_its_document_to_another_doesnt_count_it_or_keep_its_passages(w, monkeypatch):
    from sqlalchemy import update

    from app.models.kb_chunk import KBChunk
    from app.models.kb_document import KBDocument
    from app.workers import tasks

    async def other_run_finished(doc_id):
        async with w.factory() as db:
            await db.execute(update(KBDocument).where(KBDocument.id == doc_id).values(status="ready"))
            await db.commit()
    _fake_processing(monkeypatch, w, during=other_run_finished)
    kb = await _kb(w)
    doc = await _doc(w, kb, status="pending")
    await tasks.kb_ingest._process_kb_document(doc)
    assert (await _kb_row(w, kb)).total_documents == 0
    async with w.factory() as db:
        assert (await db.execute(select(KBChunk).where(KBChunk.doc_id == doc))).all() == []


async def test_a_document_left_processing_by_a_killed_worker_can_be_processed_again(w, monkeypatch):
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import update

    from app.models.kb_document import KBDocument
    from app.workers import tasks
    monkeypatch.setattr(tasks.process_kb_document_task, "delay", lambda *_a: None)
    kb = await _kb(w)
    fresh = await _doc(w, kb, status="processing", path=await _file(w, kb, "a.txt"))
    stuck = await _doc(w, kb, status="processing", path=await _file(w, kb, "b.txt"))
    async with w.factory() as db:
        await db.execute(update(KBDocument).where(KBDocument.id == stuck).values(
            status_at=datetime.now(timezone.utc) - timedelta(minutes=36)))
        await db.commit()
    w.as_user(0)
    docs = {d["id"]: d for d in (await w.client.get(f"/api/v1/knowledge-bases/{kb}/documents")).json()["data"]}
    assert (docs[fresh]["stuck"], docs[stuck]["stuck"]) == (False, True)
    url = f"/api/v1/knowledge-bases/{kb}/documents/{{}}/reprocess"
    assert (await w.client.post(url.format(fresh))).status_code == 409
    r = await w.client.post(url.format(stuck))
    assert r.status_code == 200 and (r.json()["data"]["status"], r.json()["data"]["stuck"]) == ("pending", False)
    files = {"file": ("c.txt", b"new", "text/plain")}
    assert (await w.client.put(f"/api/v1/knowledge-bases/{kb}/documents/{fresh}", files=files)).status_code == 409


async def test_an_agents_knowledge_bases_come_with_their_counts(w):
    kb = await _kb(w)
    await _doc(w, kb)
    await _doc(w, kb, status="error")
    aid = await _named_agent(w, 0, "Bot")
    await _attach(w, aid, [kb])
    w.as_user(0)
    d = (await w.client.get(f"/api/v1/agents/{aid}/knowledge-bases")).json()["data"][0]
    assert (d["total_documents"], d["documents_failed"], d["used_by"], d["in_use"]) == (1, 1, 1, True)


# ── KB3: the admin page sees failed documents ────────────────


async def test_the_admin_list_and_detail_count_failed_and_processing_documents(w):
    kb = await _kb(w, 1)
    await _doc(w, kb, 1)
    await _doc(w, kb, 1, status="error")
    await _doc(w, kb, 1, status="pending")
    w.as_user(0)
    assert (await w.client.get("/api/v1/admin/knowledge-bases")).status_code == 403
    w.users[0].is_admin = True
    rows = {r["id"]: r for r in (await w.client.get("/api/v1/admin/knowledge-bases")).json()["data"]}
    pick = lambda d: (d["total_documents"], d["documents_processing"], d["documents_failed"])  # noqa: E731
    assert pick(rows[kb]) == (1, 1, 1)
    assert pick((await w.client.get(f"/api/v1/admin/knowledge-bases/{kb}")).json()["data"]) == (1, 1, 1)


# ── Q7: uploads and processing again, limited by plan ────────


@pytest.fixture
def counter(monkeypatch):
    """The hourly limit as Redis would keep it: calls per key, 429 past the limit."""
    from fastapi import HTTPException

    from app.api.v1 import knowledge_bases
    seen: dict[str, int] = {}
    calls: list[tuple[str, int, int]] = []

    async def check(key: str, limit: int, window_seconds: int) -> None:
        calls.append((key, limit, window_seconds))
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > limit:
            raise HTTPException(429, {"code": "RATE_LIMITED", "message": "Too many requests"},
                                headers={"Retry-After": "1500"})
    monkeypatch.setattr(knowledge_bases, "check_rate_limit", check)
    return calls


async def test_new_files_and_processing_again_have_their_own_hourly_limits_by_plan(w, counter, monkeypatch):
    from app.workers import tasks
    monkeypatch.setattr(tasks.process_kb_document_task, "delay", lambda *_a: None)
    kb = await _kb(w)
    doc = await _doc(w, kb, path=await _file(w, kb))
    me = w.users[0].id
    url = f"/api/v1/knowledge-bases/{kb}/documents"
    for tier, uploads, again in (("free", 20, 10), ("pro", 100, 30), ("business", 300, 60)):
        w.users[0].tier = tier
        w.as_user(0)
        counter.clear()
        assert (await w.client.post(url, files={"file": ("a.txt", b"hi", "text/plain")})).status_code == 201
        assert (await w.client.post(f"{url}/{doc}/reprocess")).status_code == 200
        await _set_status(w, doc, "ready")
        assert (await w.client.put(f"{url}/{doc}", files={"file": ("b.txt", b"yo", "text/plain")})).status_code == 200
        await _set_status(w, doc, "ready")
        assert counter == [(f"rl:kb_uploads:{me}:personal", uploads, 3600),
                           (f"rl:kb_reprocessing:{me}:personal", again, 3600),
                           (f"rl:kb_reprocessing:{me}:personal", again, 3600)], tier


async def _set_status(w: World, doc: str, status: str) -> None:
    from sqlalchemy import update

    from app.models.kb_document import KBDocument
    async with w.factory() as db:
        await db.execute(update(KBDocument).where(KBDocument.id == doc).values(status=status))
        await db.commit()


async def test_an_organizations_kb_goes_by_its_plan_and_counts_apart(w, counter):
    org = await w.org(0, [1], tier="business")
    kb = await _kb(w, 0, share=True)
    w.users[0].tier = "free"
    w.as_user(0)
    r = await w.client.post(f"/api/v1/knowledge-bases/{kb}/documents", files={"file": ("a.txt", b"hi", "text/plain")})
    assert r.status_code == 201
    assert counter == [(f"rl:kb_uploads:{w.users[0].id}:{org}", 300, 3600)]


async def test_a_refused_attempt_doesnt_use_the_limit(w, counter):
    kb = await _kb(w)
    gone = await _doc(w, kb, status="error")
    busy = await _doc(w, kb, status="processing", path=await _file(w, kb))
    w.as_user(0)
    url = f"/api/v1/knowledge-bases/{kb}/documents"
    assert (await w.client.post(f"{url}/{gone}/reprocess")).status_code == 409
    assert (await w.client.post(f"{url}/{busy}/reprocess")).status_code == 409
    assert (await w.client.put(f"{url}/{busy}", files={"file": ("b.txt", b"yo", "text/plain")})).status_code == 409
    assert counter == []


async def test_past_the_limit_nothing_is_sent_or_changed(w, counter, monkeypatch):
    from pathlib import Path

    from app.config import get_settings
    from app.models.kb_document import KBDocument
    from app.workers import tasks
    sent: list[str] = []
    monkeypatch.setattr(tasks.process_kb_document_task, "delay", lambda doc_id: sent.append(doc_id))
    kb = await _kb(w)
    doc = await _doc(w, kb, path=await _file(w, kb))
    w.users[0].tier = "free"
    w.as_user(0)
    url = f"/api/v1/knowledge-bases/{kb}/documents"
    for _ in range(10):
        assert (await w.client.post(f"{url}/{doc}/reprocess")).status_code == 200
        await _set_status(w, doc, "ready")
    r = await w.client.post(f"{url}/{doc}/reprocess")
    assert r.status_code == 429 and r.headers["retry-after"] == "1500"
    r = await w.client.put(f"{url}/{doc}", files={"file": ("b.txt", b"yo", "text/plain")})
    assert r.status_code == 429
    async with w.factory() as db:
        assert (await db.get(KBDocument, doc)).status == "ready"
    assert len(sent) == 10
    # new files still go: their own limit
    assert (await w.client.post(url, files={"file": ("a.txt", b"hi", "text/plain")})).status_code == 201
    files = sorted(p.name for p in (Path(get_settings().UPLOAD_DIR) / w.users[0].id / "kb" / kb).iterdir())
    assert len(files) == 2  # the stored one and the new upload — no replacement was written


# ── §11: passages processed per day, by the plan of the KB's space ──


@pytest.fixture
def meter(monkeypatch):
    """Today's budget as kb_meter keeps it: used per space; reserve within the limit."""
    from app.core import kb_meter
    state = {"used": {}, "reserved": []}

    async def used_today(space: str) -> int:
        return state["used"].get(space, 0)

    async def reserve(space: str, n: int, limit: int) -> bool:
        state["reserved"].append((space, n, limit))
        if state["used"].get(space, 0) + n > limit:
            return False
        state["used"][space] = state["used"].get(space, 0) + n
        return True
    monkeypatch.setattr(kb_meter, "used_today", used_today)
    monkeypatch.setattr(kb_meter, "reserve", reserve)
    return state


async def _tier(w: World, who: int, tier: str) -> None:
    from sqlalchemy import update

    from app.models.user import User
    w.users[who].tier = tier
    async with w.factory() as db:
        await db.execute(update(User).where(User.id == w.users[who].id).values(tier=tier))
        await db.commit()


async def test_a_used_up_day_refuses_new_work_and_says_when_it_resets(w, meter, counter):
    kb = await _kb(w)
    doc = await _doc(w, kb, path=await _file(w, kb))
    await _tier(w, 0, "free")
    w.as_user(0)
    url = f"/api/v1/knowledge-bases/{kb}/documents"
    meter["used"][w.users[0].id] = 2_000
    for r in (await w.client.post(url, files={"file": ("a.txt", b"hi", "text/plain")}),
              await w.client.post(f"{url}/{doc}/reprocess"),
              await w.client.put(f"{url}/{doc}", files={"file": ("b.txt", b"yo", "text/plain")})):
        assert r.status_code == 429 and r.json()["detail"]["code"] == "KB_DAILY_LIMIT"
        assert 0 < int(r.headers["retry-after"]) <= 86_400
    assert counter == []  # the hourly limits weren't used
    from app.models.kb_document import KBDocument
    async with w.factory() as db:
        assert (await db.get(KBDocument, doc)).status == "ready"
    meter["used"][w.users[0].id] = 1_999
    assert (await w.client.post(url, files={"file": ("a.txt", b"hi", "text/plain")})).status_code == 201


async def test_an_organizations_kb_uses_its_plans_budget(w, meter, counter):
    org = await w.org(0, [1], tier="business")
    kb = await _kb(w, 0, share=True)
    await _tier(w, 0, "free")
    w.as_user(0)
    url = f"/api/v1/knowledge-bases/{kb}/documents"
    meter["used"][w.users[0].id] = 5_000  # the person's own budget doesn't matter here
    meter["used"][org] = 99_999
    assert (await w.client.post(url, files={"file": ("a.txt", b"hi", "text/plain")})).status_code == 201
    meter["used"][org] = 100_000
    assert (await w.client.post(url, files={"file": ("b.txt", b"hi", "text/plain")})).status_code == 429


async def test_a_document_that_doesnt_fit_today_isnt_processed_and_costs_nothing(w, meter, monkeypatch):
    from app.models.kb_chunk import KBChunk
    from app.models.kb_document import KBDocument
    from app.workers import tasks
    _fake_processing(monkeypatch, w)
    kb = await _kb(w)
    await _tier(w, 0, "free")
    meter["used"][w.users[0].id] = 2_000  # nothing left
    doc = await _doc(w, kb, status="pending", chunks=[("old passage", 0)])
    await tasks.kb_ingest._process_kb_document(doc)
    assert meter["reserved"] == [(w.users[0].id, 1, 2_000)]
    assert meter["used"][w.users[0].id] == 2_000
    async with w.factory() as db:
        d = await db.get(KBDocument, doc)
        assert d.status == "error" and "processing limit" in d.error_message
        assert (await db.execute(select(KBChunk).where(KBChunk.doc_id == doc))).all() == []
    assert (await _kb_row(w, kb)).total_documents == 0
    w.as_user(0)
    listed = (await w.client.get(f"/api/v1/knowledge-bases/{kb}/documents")).json()["data"][0]
    assert listed["error_code"] == "daily_limit"
    # with room left, it goes through and is counted
    meter["used"][w.users[0].id] = 0
    await _set_status(w, doc, "pending")
    await tasks.kb_ingest._process_kb_document(doc)
    assert meter["used"][w.users[0].id] == 1
    async with w.factory() as db:
        assert (await db.get(KBDocument, doc)).status == "ready"


async def test_a_document_reserves_as_many_passages_as_it_has(w, meter, monkeypatch):
    from app.core.chunking import chunk_document
    from app.workers import tasks
    long = "\n\n".join(f"Section {i}. " + "word " * 250 for i in range(6))
    expected = len(chunk_document(long, "text/plain"))
    assert expected > 2
    _fake_processing(monkeypatch, w, text=long)
    kb = await _kb(w)
    await _tier(w, 0, "pro")
    doc = await _doc(w, kb, status="pending")
    await tasks.kb_ingest._process_kb_document(doc)
    assert meter["reserved"] == [(w.users[0].id, expected, 20_000)]
