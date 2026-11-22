"""Knowledge base ingestion: extracting, chunking and embedding a document, and
re-indexing every document after the embedding model changes.
"""
import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.chunking import chunk_document
from app.core.contextualize import contextualize
from app.core.embeddings import EmbeddingError
from app.workers.celery_app import celery_app
from app.workers.loop import run_async
from app.workers.tasks import infra

logger = logging.getLogger(__name__)


_KB_SAFE_ERRORS: dict[type, str] = {
    EmbeddingError: "The embedding service is temporarily unavailable. Please retry processing in a few minutes.",
    FileNotFoundError: "The uploaded file could not be found. Please re-upload the document.",
    PermissionError: "Permission denied when reading the file. Please re-upload the document.",
    UnicodeDecodeError: "The file contains characters that could not be decoded. Please ensure the file is UTF-8 encoded.",
    ValueError: "The file content could not be processed. Please check the file format and try again.",
}


def _kb_error_message(exc: Exception) -> str:
    """Return a user-safe error message for KB document processing failures."""
    from app.core.kb_loaders import ScannedDocumentError  # loaded by then: the reading raised it
    if isinstance(exc, ScannedDocumentError):
        return f"{exc}."  # what the file is and why it can't be read (no_text)
    for exc_type, msg in _KB_SAFE_ERRORS.items():
        if isinstance(exc, exc_type):
            return msg
    return "Failed to process the document. Please try again or upload a different file."


@celery_app.task(
    name="process_kb_document",
    bind=True,
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    # DB-17: large PDFs / many embeddings can take longer than the global
    # 11min cap. Override per-task.
    soft_time_limit=1500,
    time_limit=1800,
)
def process_kb_document_task(self, doc_id: str) -> None:
    run_async(_process_kb_document(doc_id))


async def _extract_kb_text(doc) -> tuple[str, str]:
    """Text of a KB document from storage, and the content type to chunk it as
    (Word and HTML become Markdown; a PDF's tables become Markdown tables, and
    its scanned pages are read by OCR when it's on — core/kb_loaders.py)."""
    if doc.content_type == "application/pdf":
        from app.core import kb_loaders, kb_ocr
        from app.utils.storage import read_file_bytes

        def _load_pdf() -> str:
            data = read_file_bytes(doc.storage_path)
            return kb_loaders.pdf_to_markdown(data, max_chars=200_000, max_pages=50, ocr=kb_ocr.engine())
        return await asyncio.to_thread(_load_pdf), "text/plain"
    from app.schemas.knowledge_base import LOADED_DOCUMENT_TYPES
    if doc.content_type in LOADED_DOCUMENT_TYPES:
        from app.core import kb_loaders
        from app.utils.storage import read_file_bytes

        def _load() -> str:
            data = read_file_bytes(doc.storage_path)
            return kb_loaders.to_markdown(data, doc.content_type, max_chars=200_000)
        return await asyncio.to_thread(_load), "text/markdown"
    from app.utils.storage import read_text_file
    text = await asyncio.to_thread(read_text_file, doc.storage_path, max_chars=200_000)
    return text, doc.content_type


async def _note_document_failed(db: AsyncSession, doc: dict, message: str) -> None:
    """A document that couldn't be loaded, on the Activity page of its
    knowledge base's space. *doc*: its fields, read before any rollback."""
    from app.models.knowledge_base import KnowledgeBase
    from app.utils.activity import record_activity
    kb = await db.get(KnowledgeBase, doc["kb_id"])
    if kb is not None:
        await record_activity(db, org_id=kb.org_id, actor_id=doc["user_id"], event_type="kb.document_failed",
                              target_type="knowledge_base", target_id=kb.id, target_name=kb.name,
                              summary=f"{doc['filename']} couldn't be loaded into {kb.name}",
                              metadata={"filename": doc["filename"], "document_id": doc["id"], "reason": message[:200]})


async def _process_kb_document(doc_id: str) -> None:
    from app.core.kb import store_chunks
    from app.models.kb_chunk import KBChunk
    from app.models.kb_document import KBDocument, KBDocumentStatus
    from app.models.knowledge_base import KnowledgeBase

    async with infra._get_session_factory()() as db:
        result = await db.execute(select(KBDocument).where(KBDocument.id == doc_id).with_for_update())
        doc = result.scalar_one_or_none()
        if not doc:
            return
        if doc.status in KBDocumentStatus.TERMINAL:
            # A duplicate delivery of a document already done: doing it again
            # would count it twice.
            logger.info("kb_doc_already_done doc=%s status=%s", doc_id, doc.status)
            await db.rollback()
            return

        # Mark as processing (a redelivery after a crash takes it over)
        doc.status = KBDocumentStatus.PROCESSING
        doc.status_at = datetime.now(timezone.utc)
        await db.commit()
        noted = {"id": doc.id, "kb_id": doc.kb_id, "user_id": doc.user_id, "filename": doc.filename}

        async def finish(**values: Any) -> bool:
            """Only the processing → ready/error change counts: another run of
            the same document that finished first wins."""
            done = await db.execute(
                update(KBDocument)
                .where(KBDocument.id == doc_id, KBDocument.status == KBDocumentStatus.PROCESSING)
                .values(status_at=datetime.now(timezone.utc), **values)
            )
            return done.rowcount > 0

        try:
            text, chunk_as = await _extract_kb_text(doc)

            async def failed(message: str) -> None:
                # A document in error has no passages (one being replaced
                # kept its old ones until now).
                if await finish(status=KBDocumentStatus.ERROR, error_message=message):
                    await db.execute(delete(KBChunk).where(KBChunk.doc_id == doc_id))
                    await _note_document_failed(db, noted, message)
                await db.commit()

            if not text or not text.strip():
                await failed("No text content could be extracted from the file")
                return

            # Structure-aware chunks + situating context (contextual retrieval)
            chunks = chunk_document(text, chunk_as)
            if not chunks:
                await failed("Text extraction produced no usable chunks")
                return

            # Today's passage budget of the KB's space (core/kb_meter): one
            # that doesn't fit isn't processed, and costs nothing.
            from app.core import kb_meter
            kb = await db.get(KnowledgeBase, doc.kb_id)
            if kb is not None:
                space, per_day = await kb_meter.space_and_limit(db, kb)
                if not await kb_meter.reserve(space, len(chunks), per_day):
                    from app.schemas.knowledge_base import DAILY_LIMIT_MESSAGE
                    logger.info("kb_doc_over_daily_limit doc=%s space=%s n=%d", doc_id, space, len(chunks))
                    await failed(DAILY_LIMIT_MESSAGE)
                    return

            contexts = await contextualize(text, chunks, title=doc.filename)

            # Embed + store chunks in Postgres (pgvector)
            stored = await store_chunks(
                db, doc.kb_id, doc.id, [c.text for c in chunks], title=doc.filename, contexts=contexts,
            )

            # Ready, and counted in the KB's totals (ready documents only).
            # Not ours any more (another run finished it): its passages stand.
            if not await finish(status=KBDocumentStatus.READY, chunk_count=stored, error_message=None):
                await db.rollback()
                return
            await db.execute(
                update(KnowledgeBase)
                .where(KnowledgeBase.id == doc.kb_id)
                .values(
                    total_documents=KnowledgeBase.total_documents + 1,
                    total_size_bytes=KnowledgeBase.total_size_bytes + doc.size_bytes,
                )
            )
            await db.commit()

            logger.info(
                "kb_doc_processed doc=%s kb=%s chunks=%d size=%d",
                doc.id, doc.kb_id, stored, doc.size_bytes,
            )

        except Exception as exc:
            from app.core.kb_loaders import DocumentError
            if isinstance(exc, DocumentError):
                # The file itself (a scan, a broken document): expected, not a fault of ours.
                logger.warning("kb_doc_unreadable doc=%s reason=%s", doc_id, exc)
            else:
                logger.error("kb_doc_processing_failed doc=%s: %s", doc_id, exc, exc_info=True)
            await db.rollback()
            # Its passages go too: a document in error isn't searched (one
            # being replaced kept its old passages until now).
            message = _kb_error_message(exc)
            if await finish(status=KBDocumentStatus.ERROR, error_message=message):
                await db.execute(delete(KBChunk).where(KBChunk.doc_id == doc_id))
                await _note_document_failed(db, noted, message)
            await db.commit()


@celery_app.task(
    name="reindex_rag",
    autoretry_for=(ConnectionError, OSError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
    soft_time_limit=3300,
    time_limit=3540,
)
def reindex_rag_task() -> dict:
    """Re-embed RAG data whose vectors are missing or were produced by a
    different embedding model (after a provider/model change or a storage
    migration). Idempotent and resumable: already-current rows are skipped."""
    return run_async(_reindex_rag())


async def _reindex_rag() -> dict:
    from app.core import embeddings
    from app.core.kb import store_chunks
    from app.models.kb_chunk import KBChunk
    from app.models.kb_document import KBDocument, KBDocumentStatus
    from app.models.knowledge_base import KnowledgeBase

    model = embeddings.model_id()
    stats = {"documents": 0, "documents_failed": 0, "chunks": 0}

    async with infra._get_session_factory()() as db:
        # Documents of live KBs that have no chunk embedded with the current
        # model — whatever their status, so a document that failed earlier
        # (e.g. the embedding provider was down) is retried too.
        current = select(KBChunk.doc_id).where(KBChunk.embedding_model == model)
        doc_ids = (
            await db.execute(
                select(KBDocument.id)
                .join(KnowledgeBase, KnowledgeBase.id == KBDocument.kb_id)
                .where(KnowledgeBase.is_active.is_(True), KBDocument.id.not_in(current))
            )
        ).scalars().all()

        for doc_id in doc_ids:
            doc = await db.get(KBDocument, doc_id)
            was_ready = doc.status == KBDocumentStatus.READY
            try:
                text, chunk_as = await _extract_kb_text(doc)
                chunks = chunk_document(text or "", chunk_as)
                if not chunks:
                    raise ValueError("no usable text")
                contexts = await contextualize(text, chunks, title=doc.filename)
                stored = await store_chunks(
                    db, doc.kb_id, doc.id, [c.text for c in chunks], title=doc.filename, contexts=contexts,
                )
                doc.chunk_count = stored
                doc.status = KBDocumentStatus.READY
                doc.error_message = None
                await db.commit()
                stats["documents"] += 1
                stats["chunks"] += stored
            except Exception as exc:
                await db.rollback()
                doc = await db.get(KBDocument, doc_id)
                if was_ready or doc.status != KBDocumentStatus.ERROR:
                    # It has no searchable index — say so.
                    doc.status = KBDocumentStatus.ERROR
                    doc.error_message = _kb_error_message(exc)
                    doc.chunk_count = 0
                    await db.commit()
                stats["documents_failed"] += 1
                logger.warning("reindex_doc_failed doc=%s err=%s", doc_id, type(exc).__name__)

        # KB counters only count READY documents; recompute them from the
        # documents themselves so status changes above (and any earlier
        # drift) can't leave them wrong.
        if doc_ids:
            ready = (
                select(
                    func.count(KBDocument.id),
                    func.coalesce(func.sum(KBDocument.size_bytes), 0),
                )
                .where(KBDocument.kb_id == KnowledgeBase.id, KBDocument.status == KBDocumentStatus.READY)
            )
            await db.execute(
                update(KnowledgeBase)
                .where(KnowledgeBase.is_active.is_(True))
                .values(
                    total_documents=ready.with_only_columns(func.count(KBDocument.id)).scalar_subquery(),
                    total_size_bytes=ready.with_only_columns(
                        func.coalesce(func.sum(KBDocument.size_bytes), 0)
                    ).scalar_subquery(),
                )
            )
            await db.commit()

        # Owner's notes without a current-model vector (the saved runs from
        # before are never recalled, so they aren't embedded again).
        from app.models.agent_memory import AgentMemory
        while True:
            rows = (
                await db.execute(
                    select(AgentMemory)
                    .where(AgentMemory.kind == "note",
                           or_(AgentMemory.embedding.is_(None), AgentMemory.embedding_model != model))
                    .order_by(AgentMemory.created_at)
                    .limit(64)
                )
            ).scalars().all()
            if not rows:
                break
            try:
                vectors = await embeddings.embed([r.content for r in rows], "document")
            except Exception as exc:
                logger.warning("reindex_notes_failed batch=%d err=%s", len(rows), type(exc).__name__)
                break  # provider down — the next run resumes here
            for row, vec in zip(rows, vectors):
                row.embedding, row.embedding_model = vec, model
            await db.commit()
            stats["notes"] = stats.get("notes", 0) + len(rows)

        # Learned examples without a current-model vector.
        from app.models.agent_example import AgentExample
        while True:
            rows = (
                await db.execute(
                    select(AgentExample)
                    .where(or_(AgentExample.embedding.is_(None), AgentExample.embedding_model != model))
                    .limit(64)
                )
            ).scalars().all()
            if not rows:
                break
            try:
                vectors = await embeddings.embed([r.task for r in rows], "document")
            except Exception as exc:
                logger.warning("reindex_examples_failed batch=%d err=%s", len(rows), type(exc).__name__)
                stats["examples_failed"] = stats.get("examples_failed", 0) + len(rows)
                break
            for row, vec in zip(rows, vectors):
                row.embedding = vec
                row.embedding_model = model
            await db.commit()
            stats["examples"] = stats.get("examples", 0) + len(rows)

    logger.info("reindex_rag_done %s", stats)
    return stats
