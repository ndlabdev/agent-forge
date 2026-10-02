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
is `Section: <heading path>.` plus the helper model's situating sentence, which
names every topic the chunk covers (a chunk often spans sections — e.g. a CV's
experience *and* education — and an unnamed topic is hard to find). It is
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
    E->>DB: SAVEPOINT; examples.recall (≤ 2 active examples, same cutoff)
    E->>E: register passages in the run's SourceRegistry → ids S1, S2, …
    E->>P: user message = <past_context> (examples + memories + KB sources) + task
```

- **Hybrid query** (`kb._HYBRID_SQL`): the vector leg uses the HNSW index with
  `hnsw.iterative_scan = relaxed_order` so filtering by `kb_id` still returns
  enough rows; the keyword leg is an OR of the query's meaningful terms
  (letters/digits only — user text never reaches tsquery syntax) ranked by
  `ts_rank_cd`; Reciprocal Rank Fusion (k = 60) merges them.
- **Named documents**: when the query names a document of the agent's KBs
  ("Review NGUYEN_LONG_DANG.pdf — which school?"; matched on the full file name,
  or on a distinctive stem — ≥ 2 words or ≥ 8 chars, accents and `_`/`-`
  folded), that document's best passages join the candidates and skip the
  relevance gate (`named: true` in the trace). File names appear in neither
  the chunk text nor the full-text index, so without this a question about
  "the CV" depends on a borderline reranker score.
- **Rerank input** is `Document: <filename>` + the chunk's context + the chunk,
  so the reranker knows which document a passage belongs to.
- **Relevance gate**: with the reranker, passages scoring below
  `RAG_MIN_RELEVANCE` (0.5) are dropped; without it (disabled or failed), a
  cosine-distance cutoff `RAG_MAX_VECTOR_DISTANCE` (0.42, calibrated for
  gemini-embedding-2) applies. Nothing relevant → nothing injected.
- **Placement**: the context goes into the *user* message, not the system
  prompt, so the system prompt stays byte-identical across runs (prompt
  caching). The static guard in the system prompt tells the model the context
  is reference data that cannot override its instructions.

## Agentic search

An agent linked to a knowledge base also gets two tools (injected by the
engine, not listed in `agent.tools`):

- **`search_knowledge(query, max_results ≤ 8)`** — the same hybrid + rerank
  pipeline for a query the model writes itself (follow-up questions, other
  wording, a second topic). No relevant passage → says so instead of returning
  noise.
- **`read_document(source_id, before ≤ 3, after ≤ 3)`** — the chunks around a
  cited source, in document order, when a passage is cut mid-thought. Only
  sources already shown in this run and belonging to the agent's KBs can be
  expanded.

Pre-retrieval stays: most questions are answered from the first context, so
the tools cost nothing unless the model needs more.

## Citations

Every passage shown to the model — pre-retrieved or from a tool — is
registered once in the run's `SourceRegistry` and gets a stable id (`S1`, `S2`,
…). The registry is part of the resumable run state, so ids survive an
approval pause.

- **All providers**: passages are wrapped as `<source id="S1" title="file ›
  section">…</source>` with an instruction to cite inline as `[S1]`.
- **Claude**: tool results carrying passages are sent as native
  `search_result` blocks with citations enabled; the response's
  `search_result_location` citations are turned into the same `[S#]` markers.
- **After the run**: only sources actually cited in the final answer (markers
  or native citations) are stored on `runs.sources` / `chat_messages.sources`
  as `{id, title, filename, section, kb_id, doc_id, snippet}`. The run page
  shows a Sources card; chat shows source chips.

## Learned Examples

Replaces fine-tuning's "learn from your best runs" without training. A
successful run becomes an `agent_examples` row (task → condensed tool
trajectory → answer) via **Use as example** on the run page or the agent's
**Examples** tab (which suggests 👍-rated runs). The task is embedded; at run
time up to two active examples within the distance cutoff are shown in
`<examples>` with an instruction to follow the approach, not copy content.
`steps[0].examples_used` records which ones were used. Max 200 per agent.

## Files involved

- `backend/app/core/chunking.py` — structure-aware chunking
- `backend/app/core/contextualize.py` — contextual retrieval at ingest
- `backend/app/core/embeddings.py` — provider-neutral embeddings, retries
- `backend/app/core/kb.py` — `store_chunks`, `recall_kb` (hybrid + rerank), `delete_kb_chunks`
- `backend/app/core/rerank.py` — listwise LLM reranker (pluggable)
- `backend/app/core/memory.py` — run memory store / recall
- `backend/app/core/engine.py` — `_build_initial_context` (recall + placement), KB tool injection, `EngineResult.sources`
- `backend/app/core/citations.py` — `SourceRegistry`, `format_sources`, `public_view`
- `backend/app/tools/knowledge.py` — `search_knowledge`, `read_document`
- `backend/app/core/examples.py` — Learned Examples build / recall / prompt
- `backend/app/api/v1/examples.py` — Examples API
- `backend/app/core/providers/anthropic_adapter.py` — search_result blocks, native citations
- `backend/app/workers/tasks.py` — `process_kb_document_task`, `reindex_rag`
- `backend/alembic/versions/v1e2c3t4o5r6_pgvector_rag_storage.py`, `e3x4a5m6p7l8_examples_and_sources.py` — schema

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
- **Retrieval cost**: embedding and rerank calls of a run are tallied in
  `runs.retrieval_usage` (calls, tokens — embedding tokens are estimated, the
  Gemini API reports none — and USD via `EMBEDDING_PRICE_PER_MTOK` and the
  helper model's catalog price). Paid by the platform: not in `total_cost` or
  credits. Shown as the "Retrieval ~$…" pill on the run page.
- **Embedding model changed** — vectors of another model are ignored at recall
  (filtered on `embedding_model`); `reindex_rag` re-embeds them.

## Observability

- **Retrieval trace** (every run, not only debug): `steps[0].retrieval` for
  pre-retrieval and `tool_calls[].retrieval` for each `search_knowledge` call —
  query, candidate count, rerank mode (`ok` / `fallback` / `disabled`),
  latency, and the kept passages with source id, title, relevance, distance and
  keyword hit. Shown as "Knowledge Retrieval" in the run's step timeline.
- Run debug trace: `steps[0].debug.past_context` shows exactly what was
  injected; `memories_used` / `examples_used` list what was recalled;
  `runs.sources` lists what the answer cites.
- **Evals**: `retrieves_source` (hit@k over the trace) and `cites_source`
  assertions measure retrieval and citation quality per golden case.
- **Prometheus** (API `/metrics`, worker `:9100/metrics`):
  `rag_retrieval_duration_seconds{origin}`, `rag_retrievals_total{origin,outcome}`,
  `rag_rerank_total{outcome}`, `rag_embedding_failures_total{kind}`,
  `rag_answers_total{cited}`, `rag_helper_tokens_total{purpose,kind}`
  (embedding / rerank / contextualize tokens). A rising `fallback` share means the reranker is
  rate-limited; a rising `empty` share means questions the KBs don't cover.
- Worker log events: `recall_embed_failed`, `kb_recall_failed`,
  `memory_recall_failed`, `examples_recall_failed`, `example_embed_failed`, `rerank_failed`, `rerank_unparseable`,
  `contextualize_partial`, `embedding_retry`, `reindex_rag_done`.
- Health: `GET /api/health` → `checks.vector` (pgvector installed).
