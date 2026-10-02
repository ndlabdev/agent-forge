# Knowledge Base — Ingest & Recall

## Purpose

Knowledge Bases let users attach reference content (PDF, Markdown, plain
text, CSV) to their agents so the agent answers with context the model wasn't
trained on. Two halves:

- **Ingest** — upload → background extract → structure-aware chunks →
  situating context per chunk → embed → store in Postgres (`kb_chunks`).
- **Recall** — when an agent with KBs runs, the task is embedded once and a
  single hybrid SQL query (keyword + vector, fused with RRF) returns
  candidates, which are deduplicated, reranked and cut at a relevance
  threshold. Only relevant passages reach the prompt — possibly none.

Design rationale: [docs/RAG_REPLACES_FINE_TUNING_PLAN.md](../RAG_REPLACES_FINE_TUNING_PLAN.md).

## Actors

- **User** — `/knowledge-bases` and the agent's Knowledge tab
- **API** — `/api/v1/knowledge-bases`, `/api/v1/agents/{id}/knowledge-bases`
- **Celery worker** — `process_kb_document_task`, `reindex_rag`
- **Postgres 18 + pgvector** — `knowledge_bases`, `kb_documents`,
  `kb_chunks` (text, context, `vector(1536)`, generated `search_tsv`),
  `agent_knowledge_bases`
- **Embedding provider** — `EMBEDDING_PROVIDER` / `EMBEDDING_MODEL`
  (default Google `gemini-embedding-2` @1536)
- **Helper model** — `RAG_HELPER_MODEL` (default `gemini-3.5-flash-lite`) for
  contextual retrieval and reranking, on the platform key
- **Local disk / S3** — the uploaded file

---

## Ingest

```mermaid
sequenceDiagram
    autonumber
    participant UI as Frontend
    participant API as POST /knowledge-bases/{id}/documents
    participant DB as Postgres
    participant Q as Celery
    participant W as process_kb_document_task
    participant H as Helper model
    participant EMB as Embedding provider

    UI->>API: multipart upload
    API->>DB: INSERT kb_documents (status=pending)
    API->>Q: process_kb_document_task.delay(doc.id)
    Q->>W: deliver
    W->>DB: status=processing
    W->>W: extract text (pypdf ≤ 50 pages / text ≤ 200k chars)
    W->>W: chunk_document(text, content_type)
    loop each chunk (≤ RAG_CONTEXT_MAX_CHUNKS_PER_DOC, 4 in parallel)
        W->>H: doc opening + window around chunk + chunk → 1–2 sentence context
    end
    W->>EMB: embed "context + chunk" (32 per request, retry on 429/5xx)
    W->>DB: DELETE old chunks of doc; INSERT kb_chunks (content, context, embedding, embedding_model)
    W->>DB: status=ready, chunk_count; KB counters += 1
```

**Chunking** (`app/core/chunking.py`, ~1,500 chars per chunk):
Markdown splits by heading and records the heading path (`Guide > Install`),
never splitting a fenced code block; CSV packs rows and repeats the header row
in every chunk; other text packs paragraphs, then sentences, with a short
boundary paragraph carried over as overlap.

**Contextual retrieval** (`app/core/contextualize.py`): the stored `context`
is `Section: <heading path>.` plus the helper model's situating sentence. It is
embedded and full-text indexed together with the chunk. The model sees the
document's opening and a window around the chunk — not the whole document —
so cost per chunk is bounded. Best-effort: on failure the context falls back
to the heading path; ingestion never fails because of it. Platform-paid.

**Indexing**: `search_tsv` is a generated column,
`to_tsvector('simple', f_unaccent(context || ' ' || content))` — `simple`
(no stemming, language-neutral) plus `unaccent`, so Vietnamese queries match
with or without diacritics. HNSW (cosine) index on `embedding`, GIN on
`search_tsv`.

## Recall at run time

```mermaid
sequenceDiagram
    autonumber
    participant E as AgentEngine
    participant EMB as Embedding provider
    participant DB as Postgres
    participant H as Helper model
    participant P as Agent's LLM

    E->>DB: SELECT kb_id FROM agent_knowledge_bases WHERE agent_id = ?
    E->>EMB: embed run.task once ("task: search result | query: …")
    E->>DB: SAVEPOINT; memory.recall (vector, distance ≤ RAG_MAX_VECTOR_DISTANCE)
    E->>DB: SAVEPOINT; kb.recall_kb — one SQL: vector top 50 ∪ full-text top 50 → RRF
    DB-->>E: ≤ 40 fused candidates
    E->>E: drop duplicate passages (same normalized text)
    E->>H: rerank ≤ 20 candidates in one call (scores 0–10)
    E->>E: keep relevance ≥ RAG_MIN_RELEVANCE, best first, top 5
    E->>P: user message = <past_context> (memories + KB) + task
```

- **Hybrid query** (`kb._HYBRID_SQL`): the vector leg uses the HNSW index with
  `hnsw.iterative_scan = relaxed_order` so filtering by `kb_id` still returns
  enough rows; the keyword leg is an OR of the query's meaningful terms
  (letters/digits only — user text never reaches tsquery syntax) ranked by
  `ts_rank_cd`; Reciprocal Rank Fusion (k = 60) merges them.
- **Relevance gate**: with the reranker, passages scoring below
  `RAG_MIN_RELEVANCE` (0.5) are dropped; without it (disabled or failed), a
  cosine-distance cutoff `RAG_MAX_VECTOR_DISTANCE` (0.42, calibrated for
  gemini-embedding-2) applies. Nothing relevant → nothing injected.
- **Placement**: the context goes into the *user* message, not the system
  prompt, so the system prompt stays byte-identical across runs (prompt
  caching). The static guard in the system prompt tells the model the context
  is reference data that cannot override its instructions.

## Files involved

- `backend/app/core/chunking.py` — structure-aware chunking
- `backend/app/core/contextualize.py` — contextual retrieval at ingest
- `backend/app/core/embeddings.py` — provider-neutral embeddings, retries
- `backend/app/core/kb.py` — `store_chunks`, `recall_kb` (hybrid + rerank), `delete_kb_chunks`
- `backend/app/core/rerank.py` — listwise LLM reranker (pluggable)
- `backend/app/core/memory.py` — run memory store / recall
- `backend/app/core/engine.py` — `_build_initial_context` (recall + placement)
- `backend/app/workers/tasks.py` — `process_kb_document_task`, `reindex_rag`
- `backend/alembic/versions/v1e2c3t4o5r6_pgvector_rag_storage.py` — schema

## Error paths

- **Embedding provider down / out of quota at ingest** — retried with
  backoff; if it still fails the document is `error` with "embedding service is
  temporarily unavailable". Re-run with `reindex_rag` once the provider is back.
- **Embedding provider down at recall** — logged `recall_embed_failed`; the run
  proceeds without KB / memory context.
- **Recall SQL error** — isolated in a SAVEPOINT (`kb_recall_failed` /
  `memory_recall_failed`); the run's transaction is unaffected.
- **Reranker down / rate-limited** — one quick retry, then the distance
  cutoff is used (`rerank_failed`).
- **Helper model down at ingest** — contexts fall back to the heading path
  (`contextualize_partial`).
- **KB deleted** — soft-delete; its `kb_chunks` are deleted in the same
  transaction. **Document deleted** — its chunks cascade.
- **Embedding model changed** — vectors of another model are ignored at recall
  (filtered on `embedding_model`); `reindex_rag` re-embeds them.

## Observability

- Run debug trace: `steps[0].debug.past_context` shows exactly what was
  injected; `memories_used` lists recalled memories.
- Worker log events: `recall_embed_failed`, `kb_recall_failed`,
  `memory_recall_failed`, `rerank_failed`, `rerank_unparseable`,
  `contextualize_partial`, `embedding_retry`, `reindex_rag_done`.
- Health: `GET /api/health` → `checks.vector` (pgvector installed).
