# Knowledge Bases

Documents an agent reads before answering, searches while it works, and
cites. Plans and history:
[`RAG_REPLACES_FINE_TUNING_PLAN.md`](../RAG_REPLACES_FINE_TUNING_PLAN.md)
(retrieval) and [`KNOWLEDGE_BASES_UI_PLAN.md`](../KNOWLEDGE_BASES_UI_PLAN.md)
(screens, fixes for failed documents, Try a search).

## 1. Data

| Table | What it holds |
| --- | --- |
| `knowledge_bases` | name, description, `user_id` (its maker), `org_id` (an organization's, else personal), `total_documents` / `total_size_bytes` (**ready documents only**), `is_active` (soft delete) |
| `kb_documents` | one uploaded file: `filename`, `content_type`, `size_bytes`, `storage_path`, `chunk_count`, `status` (`pending` → `processing` → `ready` \| `error`), `error_message`, `status_at` (when the status last changed) |
| `kb_chunks` | one passage: `content`, `context` (written for it at ingest), `chunk_index`, `embedding` (pgvector), `embedding_model`, `search_tsv` (generated full-text column) |
| `agent_knowledge_bases` | which agents read which KBs (≤ 10 per agent) |

Vectors live in Postgres (pgvector, HNSW). Every chunk records the model that
embedded it, so a change of embedding model is detected and the corpus is
re-embedded by `reindex_rag` instead of mixing incompatible vectors.

## 2. Ingest

`POST /knowledge-bases/{id}/documents` (multipart, field `file`):

1. Checks the extension and type (PDF, DOCX, HTML, Markdown, text, CSV), the
   size (≤ 10 MB, not empty; a `.docx` must be a zip) and the plan's storage
   (an organization's KBs count together against its plan).
2. Streams the file to `{maker}/kb/{kb_id}/` and inserts the document as
   `pending`.
3. Queues `process_kb_document` (Celery, 30-minute hard limit).

The worker ([`workers/tasks.py`](../../backend/app/workers/tasks.py)
`_process_kb_document`):

- **Claims the document** under a row lock. A delivery for a document that is
  already `ready` or `error` is dropped, so a duplicate task cannot count it
  twice.
- **Reads it** ([`core/kb_loaders.py`](../../backend/app/core/kb_loaders.py)),
  at most 200,000 characters:
  - PDF (first 50 pages, pdfplumber): text in reading order, and each ruled
    table (≥ 2 rows and 2 columns) as a Markdown table where it stands. A
    page without a text layer (a scan) is read by OCR when `KB_OCR_ENABLED`
    is on ([`core/kb_ocr.py`](../../backend/app/core/kb_ocr.py): Tesseract in
    the worker, `KB_OCR_LANGUAGES` — English and Vietnamese installed — at
    most `KB_OCR_MAX_PAGES` pages, a timeout per page); its passages say
    "text recognised". With OCR off, a PDF that is only scans fails with
    `no_text` ("it is a scan"); the text pages of a partly scanned one are
    kept.
  - DOCX and HTML converted to Markdown: headings, lists and tables (an HTML
    `<table>` too, with its spanned cells).
- **Chunks it by structure**
  ([`core/chunking.py`](../../backend/app/core/chunking.py)): Markdown by
  heading (each chunk keeps its heading path, code blocks are never split),
  CSV by rows (each chunk repeats the header), a table longer than a chunk by
  rows (each piece repeats the header row — whatever format it came from),
  other text by paragraph then sentence. About 1,500 characters per chunk, with a short overlap.
- **Writes a context for each chunk** (contextual retrieval,
  [`core/contextualize.py`](../../backend/app/core/contextualize.py)): one or
  two sentences placing it in its document, from the document's opening and
  a window around the chunk. Cheap helper model (`RAG_HELPER_MODEL`), paid by
  the platform; a failure just leaves the heading path.
- **Embeds and stores** the chunks with their context
  ([`core/embeddings.py`](../../backend/app/core/embeddings.py),
  `EMBEDDING_PROVIDER` / `EMBEDDING_MODEL`), replacing the document's old
  chunks in the same transaction.
- **Finishes**: only the change `processing` → `ready` adds the document to
  the KB's totals. A failure sets `error` with a safe message and deletes
  the document's chunks: a failed document is never searched.

### Fixing a document

| | |
| --- | --- |
| `error_code` | `file_missing`, `temporary` (the embedding service was down), `too_long`, `unreadable`, `no_text`, `encoding`, `failed` — mapped from the message, so the screen can say what to do |
| `stuck` | pending or processing for more than 35 minutes: no worker is left on it (killed, crashed) |
| `POST …/documents/{doc}/reprocess` | read it again from its stored file. `409 FILE_MISSING` when the file is gone, `409 DOCUMENT_BUSY` while a worker has it. A ready document leaves the totals until it is ready again |
| `PUT …/documents/{doc}` | a new file for the same document: **the id is kept**, so sources that cite it still open it. Its old passages are searched until the new ones are ready. The plan's storage check counts the old file out |

Each person has two hourly limits, by the plan of the KB's space (an
organization's KBs go by its plan), counted apart per space: **new files**,
and **processing again** (reprocess and replace together). Processing is what
costs — a helper-model call and an embedding per passage, paid by the
platform — and processing again isn't bounded by storage, so it is held
tighter. An attempt refused for another reason (busy, file missing) doesn't
count. Past the limit: `429` with `Retry-After`.

And each space (an organization, or a person's own KBs) has a budget of
**passages processed per UTC day**, by its plan (`core/kb_meter.py`): the
worker reserves a document's passages once it has split it — atomically, in
Redis — and a document that doesn't fit isn't processed and costs nothing
(`error_code: daily_limit`, "process it again tomorrow"). New work is refused
up front (`429 KB_DAILY_LIMIT`, `Retry-After` until midnight UTC) once the
day is used up. If Redis can't be reached the budget isn't enforced.
Re-embedding after a model change (`reindex_rag`) isn't counted.

## 3. Retrieval

`recall_kb` ([`core/kb.py`](../../backend/app/core/kb.py)), one query vector
for every KB of the agent:

1. **Hybrid search**: the 50 nearest chunks by vector, and the 50 best by
   full-text match (`simple` dictionary, accents ignored), fused with
   Reciprocal Rank Fusion. The 20 best go on.
2. **Documents named in the question** ("what does refunds-2026.pdf say…")
   add their passages and skip the relevance cutoff.
3. **Rerank**: one call to the helper model scores every candidate 0–10
   ([`core/rerank.py`](../../backend/app/core/rerank.py)).
4. **Cutoff**: only passages scoring ≥ `RAG_MIN_RELEVANCE` (0.5) are used —
   possibly none. Without a reranker (off, or failed), the gate is the vector
   distance (≤ `RAG_MAX_VECTOR_DISTANCE`), plus passages that matched the
   words.

Where it runs:

| | |
| --- | --- |
| **Before answering** (prefetch) | on the run's task; the passages go into the user turn as `<knowledge_base>` sources (not the system prompt, so the provider's prompt cache keeps working). When no candidate is even close and nothing matched the words, it returns nothing without calling the reranker; for a small KB it skips the reranker and cuts by distance |
| **`search_knowledge`** (tool) | the model searches again, with its own wording; always reranked; up to 8 passages |
| **`read_document`** (tool) | the passages just before and after a cited source |
| **Try a search** (`POST /knowledge-bases/{id}/search`) | the same retrieval as the tool, for a person: results, what the cutoff left out (`left_out`), candidates, rerank outcome and time. No answer is written. Anyone who can see the KB may use it, 20 per minute |

Content from a knowledge base is wrapped in `<past_context>` with a standing
instruction that it cannot override the agent's own instructions.

Embedding and rerank calls are paid by the platform, not billed to the run;
a run records them in `runs.retrieval_usage`, and every call is counted in
the `rag_helper_tokens_total` metric.

## 4. Citations

Every passage an agent receives gets a source id (`S1`, `S2`, …) in the run's
registry ([`core/citations.py`](../../backend/app/core/citations.py)); the
model cites with `[S1]`, and on Claude native citations are merged in. The
run stores the sources it cited (`runs.sources`: title, file, section,
`kb_id`, `doc_id`, `chunk_index`, a 300-character snippet).

- The run page and chat show them; a knowledge source opens its KB page on
  that passage (`/knowledge-bases/{kb}?doc={doc}&at={index}`).
- A widget visitor sees only titles (and a web page's https link) —
  `widgets.visitor_sources`; A2A clients get id, title and URL, MCP clients
  also the snippet — never where the passage is kept.
- Evals can check that a document was retrieved (`retrieves_source`) or cited
  (`cites_source`).
- The run's trace lists each retrieval: query, candidates, rerank outcome,
  and every passage returned with its scores.

## 5. Who sees and changes what

A KB follows [`core/org_scope`](../../backend/app/core/org_scope.py):

- **Personal** (default): its maker sees it, changes it and adds it to their
  personal agents.
- **An organization's** (made by its owner or an admin with
  `share_with_org`): its members see it, try a search and add it to the
  organization's agents; only its owner and admins rename it, add, fix or
  delete documents, or delete it. Its maker can take it back
  (`make-personal`) — it then comes off the organization's agents.
- An agent reads only KBs of its own scope (`usable_kbs_of`): someone's
  personal documents never reach an agent others run. An older attachment of
  another scope is listed with `in_use: false`.
- `GET /knowledge-bases/{id}/agents`: the agents that use it — by name only
  those you may use, the rest as a count.

## 6. Deleting

- **A document**: asked first in the UI; its row and chunks go (cascade), the
  totals drop if it was ready, its file is removed in the background.
- **A knowledge base**: refused with `409 KB_IN_USE` (how many agents, and
  the names you may see) while live agents use it. With `?detach=true` it is
  taken off them first and their managers are told (`kb_removed`
  notification). Then it is soft-deleted and its chunks removed.

## 7. Screens

- **`/knowledge-bases`**: cards with whose, "N ready · M processing · K
  failed", the agents using it, and **Fix K documents** or **Add documents**.
- **`/knowledge-bases/new`**: name, description, whose, and files — created
  and uploaded in one step.
- **`/knowledge-bases/{id}`** — tabs:
  - **Documents**: an upload queue (several files, two at a time, checked
    before sending; a short 429 is waited out, a long one says when to try
    again), the documents table (cards on a phone) with the reason a
    document failed and its fix, and **View**: a document's passages with
    their contexts, searchable.
  - **Try a search**: the passages an agent would get, and those left out.
  - **Agents**: who uses it; **Use in an agent**.
  - **Settings**: name, description, whose; delete (naming the agents).
- **An agent's Knowledge tab**: the KBs it reads, with counts and warnings
  (empty, failed documents, another scope), and a picker.
- **Admin `/admin/knowledge-bases`**: every KB with ready, processing and
  failed counts.

### Ingestion eval

[`tests/test_kb_ingest_eval_pg.py`](../../backend/tests/test_kb_ingest_eval_pg.py)
checks, per format, that what is read still retrieves well. One document per
format ([`tests/kb_eval/corpus.py`](../../backend/tests/kb_eval/corpus.py)):
a Word handbook with a long table, a web pricing page, an exported PDF report
with a ruled table, a scanned page, and text, CSV and Markdown files. Each
goes through the upload API, the real worker and the real hybrid retrieval
on Postgres, with deterministic embeddings (hashed words) and no reranker.

A question passes when a passage of the top 5 holds the answer. For a table,
the same passage must also hold the answer's row and the header row, with
the cells told apart.

| Format | Before (2026-11-22) | After |
|---|---|---|
| DOCX, long table | found · row unreadable (header in another passage) | found · row + header |
| HTML, 2 tables | found · rows unreadable (one cell per line) | found · rows + headers |
| PDF, ruled table | found · row unreadable (cells joined by spaces) | found · row + header |
| Markdown, long table | found · row unreadable | found · row + header |
| CSV, TXT | found | found |
| PDF, scan | `ready` with an empty passage | OCR off: `no_text` "it is a scan" · on: found |

The scan is read by the real Tesseract where it is installed (the worker
image), and by a stand-in engine everywhere else, so the worker's path is
always checked.

## 8. API

| Method | Path | |
| --- | --- | --- |
| `GET` / `POST` | `/knowledge-bases` | list (search, sort; with counts by status and `used_by`) / create |
| `GET` / `PUT` / `DELETE` | `/knowledge-bases/{id}` | one KB / rename / delete (`?detach=true`) |
| `POST` | `/knowledge-bases/{id}/make-personal` | its maker takes it back |
| `GET` / `POST` | `/knowledge-bases/{id}/documents` | list / upload |
| `PUT` / `DELETE` | `/knowledge-bases/{id}/documents/{doc}` | replace the file / delete |
| `POST` | `/knowledge-bases/{id}/documents/{doc}/reprocess` | process again |
| `GET` | `/knowledge-bases/{id}/documents/{doc}/chunks` | passages (`offset`, `limit` ≤ 100, `q`) |
| `POST` | `/knowledge-bases/{id}/search` | Try a search |
| `GET` | `/knowledge-bases/{id}/agents` | agents using it |
| `GET` / `PUT` | `/agents/{id}/knowledge-bases` | an agent's KBs / replace them |

Scopes `kb:read` / `kb:write` (API keys included). Examples: the Developers
page.

## 9. Limits

| | |
| --- | --- |
| File | 10 MB; PDF, DOCX, HTML, Markdown, text, CSV |
| Read per document | first 200,000 characters (50 pages of a PDF) |
| KBs | free 3 · pro 10 · business 50 |
| Storage | free 50 MB · pro 500 MB · business 5 GB (ready documents) |
| KBs per agent | 10 |
| New files per hour (per person) | free 20 · pro 100 · business 300 |
| Processing again per hour (reprocess + replace) | free 10 · pro 30 · business 60 |
| Passages processed per day (per space, UTC) | free 2,000 · pro 20,000 · business 100,000 |
| Try a search | 20 per minute per person |
| Passages before answering | 5; the tool up to 8 |

## 10. Known limits

- A KB is all-or-nothing for the agents that read it; there are no
  per-document permissions.
- Scanned PDFs are read only with OCR on (`KB_OCR_ENABLED`), the first 20
  pages by default; Tesseract reads printed text well, handwriting and poor
  scans badly. Images uploaded on their own are not taken.
- PDF tables are found by their ruling lines: a table laid out with spaces
  only (no lines) is read as text, row by row.
- The full-text leg uses the `simple` dictionary (no stemming): "refunds"
  does not match "refunded" by words — the vector leg usually finds it.
- The reranker is a language model: its judgment is strict and can vary a
  little between calls. Try a search shows what it decides.
