# Runs — Single-Shot Agent Executions

A **run** is one fire-and-forget execution of an agent against a user-supplied
task. The browser POSTs the task, a Celery worker drives the agent engine
end-to-end, and intermediate output streams back over a WebSocket while the
final answer is persisted to Postgres.

Runs are the foundational primitive of AgentForge — chat, workflows, and
schedules all compose on top of `_execute_inner` in
[`backend/app/workers/tasks.py:136`](../../backend/app/workers/tasks.py).

---

## 1. Purpose

A run answers: *"Given this task, what does the agent do and what does it
produce?"* The contract is:

- **Input**: an agent ID, a `task` string, optionally uploaded files.
- **Output**: a `Run` row with final text, per-step trace, token/cost
  accounting, and any generated attachments.
- **Side effects**: credits debited, agent stats updated, long-term memory
  written to ChromaDB, optional notification / webhook fired.

Runs are isolated — chat layers a conversation history on top via the
`history` parameter in [`engine.py:234`](../../backend/app/core/engine.py).

---

## 2. Lifecycle states

The `RunStatus` constants live in
[`backend/app/models/run.py:10`](../../backend/app/models/run.py):

```python
PENDING   # row created, Celery task enqueued
RUNNING   # worker picked it up, credits reserved, engine started
SUCCESS   # engine returned end_turn
ERROR     # any exception, including BUDGET_EXCEEDED / BYOK_ERROR / tool failures
TIMEOUT   # engine wall-clock exceeded TIMEOUT_SECONDS (120s default)
```

Two derived sets matter:

- `ACTIVE = {PENDING, RUNNING}` — counts against the concurrency limit
  ([`models/run.py:18`](../../backend/app/models/run.py)).
- `TERMINAL = {SUCCESS, ERROR, TIMEOUT}` — final, immutable, can be rated /
  exported / re-run ([`models/run.py:19`](../../backend/app/models/run.py)).

```mermaid
stateDiagram-v2
    [*] --> PENDING : POST /agents/{id}/run
    PENDING --> RUNNING : worker dequeue + reserve credits
    PENDING --> ERROR : reservation fails
    RUNNING --> SUCCESS : engine end_turn
    RUNNING --> ERROR : exception
    RUNNING --> TIMEOUT : > 120s
    SUCCESS --> [*]
    ERROR --> [*]
    TIMEOUT --> [*]
```

Transitions out of `RUNNING` always release reserved credits via
`_release_credits` ([`workers/tasks.py:443`](../../backend/app/workers/tasks.py)).
On success, the reservation is upgraded in place from `type="reservation"`
to `type="deduction"` ([`workers/tasks.py:369`](../../backend/app/workers/tasks.py)).

---

## 3. Creating a run

Two endpoints, same backing function — both call `_preflight_and_create_run`
at [`runs.py:54`](../../backend/app/api/v1/runs.py).

- **`POST /agents/{agent_id}/run`** — JSON `{"task": "...", "debug": false}`
  for the no-file case ([`runs.py:157`](../../backend/app/api/v1/runs.py)).
- **`POST /agents/{agent_id}/run/upload`** — `multipart/form-data` with
  `task`, `debug`, and `files` ([`runs.py:169`](../../backend/app/api/v1/runs.py)).
  `UPLOAD_MAX_FILES_PER_RUN` caps the count; per-tier image limits come
  from `TIER_IMAGE_LIMITS` at [`engine.py:643`](../../backend/app/core/engine.py).
  Files are written under a pre-generated `run_id` *before* the DB row, so
  the orphan directory is cleaned up at
  [`runs.py:258`](../../backend/app/api/v1/runs.py) if creation fails.

### Preflight checks

`_preflight_and_create_run` runs four checks in order:

1. **Ownership** — `get_owned_agent` verifies user/org access ([`runs.py:70`](../../backend/app/api/v1/runs.py)).
2. **Vision-capable model selection** — `select_model(tier, preference, task, has_images=...)` at [`runs.py:85`](../../backend/app/api/v1/runs.py); `has_image_attachments` at [`engine.py:658`](../../backend/app/core/engine.py) decides from `content_type`.
3. **Credit balance** (skipped if a matching BYOK key exists) — raises `INSUFFICIENT_CREDITS` (402).
4. **Concurrent run limit** — guarded by `pg_advisory_xact_lock` keyed on user ID to prevent TOCTOU between two concurrent submissions ([`runs.py:109`](../../backend/app/api/v1/runs.py)).

After all checks pass, the row commits with `status=PENDING` and
`run_agent_task.delay(run.id)` enqueues the Celery job.

---

## 4. Engine inner loop

`AgentEngine.run` at [`engine.py:226`](../../backend/app/core/engine.py)
runs as a single async coroutine inside the Celery worker. The shape is:

```mermaid
flowchart TD
    A[engine.run] --> B[select_model<br/>tier + preference + has_images]
    B --> C[get_tools_async]
    C --> D[Recall memories + KB concurrently]
    D --> E[Build system prompt<br/>instructions + past_context]
    E --> F[Build user message<br/>text + multimodal blocks]
    F --> G{Loop step 1..max_steps}
    G --> H[Stream LLM call]
    H --> I{stop_reason?}
    I -->|tool_use| J[Execute tool<br/>± approval gate]
    J --> K[Append tool_result]
    K --> G
    I -->|end_turn| L[Return EngineResult]
    I -->|max_tokens| M[Inject 'Continue.']
    M --> G
    G -.->|max_steps| N[RuntimeError]
    G -.->|cost > budget| O[Budget exceeded]
```

### Step-by-step

1. **Model selection** — `llm_router.select_model(user_tier, agent.model_preference, run.task, has_images=has_images)` at [`engine.py:241`](../../backend/app/core/engine.py). For image runs it forces a vision-capable model regardless of preference.
2. **Tool loading** — `get_tools_async(agent.tools, user_id=run.user_id)` at [`engine.py:246`](../../backend/app/core/engine.py). Each tool is bound to the run context so side effects are attributable.
3. **Memory + KB recall (concurrent)** — `asyncio.gather(..., return_exceptions=True)` at [`engine.py:271`](../../backend/app/core/engine.py). Both are best-effort — a ChromaDB outage degrades the run instead of failing it.
4. **System prompt construction** — the agent's `system_prompt` is wrapped in `<system_instructions>` and recalled context in `<past_context>` with an explicit warning that the latter must not override the former ([`engine.py:301`](../../backend/app/core/engine.py)). This is the primary defence against memory/KB prompt injection.
5. **User message assembly** — when `run.attachments` exists, `_build_message_with_attachments` at [`engine.py:682`](../../backend/app/core/engine.py) inlines text/CSV/MD as fenced blocks, extracts PDF text via pypdf, base64-encodes images as Anthropic-style `image` blocks, or notes binary files by name only.
6. **The loop** — up to `min(agent.max_steps, MAX_STEPS=15)` iterations of: LLM call via `_call_with_streaming` (streams `text_delta` per token), budget guard (raises if `total_cost > agent.max_budget`), and tool execution gated optionally by `_wait_for_approval` for HITL. `end_turn` returns the result; `max_tokens` injects `"Continue."` and loops; anything else returns what we have.
7. **Return value** — an `EngineResult` dataclass at [`engine.py:30`](../../backend/app/core/engine.py) with `result`, `steps`, `total_tokens`, `total_cost`, `model_used`, `attachments`.

### Event emission

`_emit` at [`engine.py:313`](../../backend/app/core/engine.py) wraps every
emit in try/except — streaming failures never poison the run.

| Event              | Emitted at                                                  |
|--------------------|-------------------------------------------------------------|
| `step_start`       | beginning of each iteration                                 |
| `text_delta`       | per-token during LLM streaming                              |
| `tool_call`        | before each tool execution                                  |
| `tool_result`      | after each tool execution (`ok: bool`)                      |
| `approval_needed`  | when HITL approval is required                              |
| `status_change`    | from worker on `RUNNING` transition                         |
| `done`             | from worker AFTER the final DB commit                       |

---

## 5. Debug mode (sandbox)

`POST /agents/{agent_id}/sandbox` at
[`runs.py:566`](../../backend/app/api/v1/runs.py) creates a throwaway
execution that **bypasses billing, DB persistence, and concurrency limits**.
Used by the developer playground and `/admin` system-prompt testing.

- **No DB row, no Celery** — inline via `asyncio.create_task` → `_execute_sandbox` at [`runs.py:460`](../../backend/app/api/v1/runs.py).
- **Forced cheapest model** — `min(models, key=credit_cost)` keeps the playground free.
- **Hard caps**: `_SANDBOX_MAX_STEPS=5`, `_SANDBOX_TIMEOUT=60s`, `_SANDBOX_MAX_BUDGET=$0.10`, `_SANDBOX_RATE_LIMIT=3` per window ([`runs.py:443`](../../backend/app/api/v1/runs.py)).
- **Side-effect-free tool allowlist** — built-in tools only, with `email_send`, `slack_notify`, `s3_upload` blocked. Custom HTTP and MCP tools are rejected too — the sandbox is a prompt playground, not a free pass to call billable APIs ([`runs.py:515`](../../backend/app/api/v1/runs.py), SEC-H10).
- **Owner-validated WS** — `sandbox:owner:{id}` Redis key pins the run to its creator before WebSocket subscription is allowed ([`runs.py:1119`](../../backend/app/api/v1/runs.py)).

### Debug trace

When a normal run is created with `debug=true`, every step gets an extra
`debug` block on `step_record["debug"]` containing the truncated system
prompt (step 1 only), message count, last user message, and raw response
text ([`engine.py:430`](../../backend/app/core/engine.py)). `GET
/runs/{run_id}/trace` at [`runs.py:299`](../../backend/app/api/v1/runs.py)
reads them back, **redacting secrets** by decrypting the user's `Secret`
rows and removing matching substrings — guards against echoing resolved
`{{SECRET_NAME}}` Bearer headers a tool may have logged (SEC-H4).

---

## 6. Re-run

`POST /runs/{run_id}/rerun` at
[`runs.py:371`](../../backend/app/api/v1/runs.py) clones a failed run:

- Only `ERROR` and `TIMEOUT` are eligible — rejects success/in-progress.
- Upload attachments are reused **by reference** — files stay at their
  original path (safe because run uploads are only deleted via explicit
  `delete_run_files`, never TTL).
- Tier image limits are **re-validated** against current tier — a downgrade
  raises `IMAGE_LIMIT_EXCEEDED`.

The clone goes through the standard preflight and a fresh Celery dispatch.

---

## 7. Attachments — user uploads

Lifecycle:

1. `POST /agents/{id}/run/upload` writes each file via `save_upload` to
   `UPLOAD_DIR/{user_id}/{run_id}/{file_id}_{filename}` (local) or the same
   key prefix in S3.
2. Engine reads the bytes via `get_storage().read_file(...)` and injects
   content into the user message ([`engine.py:721`](../../backend/app/core/engine.py)).
3. Worker captures the original upload paths *before* engine start and
   calls `_cleanup_specific_files` after `engine.run()` returns
   ([`workers/tasks.py:319`](../../backend/app/workers/tasks.py)).
4. The Celery beat `cleanup_orphan_uploads_task` deletes any directories
   older than 1 hour as a safety net for crashed runs
   ([`workers/tasks.py:1229`](../../backend/app/workers/tasks.py)).

Encoding in `_build_message_with_attachments`:

| Content type                  | Treatment                                                             |
|-------------------------------|-----------------------------------------------------------------------|
| `image/png\|jpeg\|webp\|gif`  | base64 → Anthropic `image` block; capped at `tier.max_images`         |
| `text/plain\|csv\|markdown`   | UTF-8 → fenced code block, per-file `_MAX_PER_FILE_CHARS=12_000`      |
| `application/pdf`             | `pypdf.extract_text` → inlined, same cap                              |
| anything else                 | mentioned by filename + size; binary contents not shown               |

A global `_MAX_TOTAL_ATTACHMENT_CHARS=24_000` cap stops many small files
from blowing the context budget.

---

## 8. Generated attachments

The `file_create` built-in tool (and a few others) emits an `attachment`
dict in its result `metadata`. The engine collects these into
`generated_attachments` at [`engine.py:491`](../../backend/app/core/engine.py)
and the worker **merges** them with user uploads onto `run.attachments`
at [`workers/tasks.py:343`](../../backend/app/workers/tasks.py). Because
`_cleanup_specific_files` is told only the *original* upload paths,
generated files **persist** and remain downloadable via `GET /files/{id}`.

- **User uploads**: ephemeral. Deleted after the engine finishes.
- **Tool-generated files**: durable. Downloadable until explicitly deleted.

---

## 9. Cost tracking

Each model has a `credit_cost` integer in `ai_models`, read via
`llm_router.get_credit_cost`. At run start:

- **BYOK** (matching `UserApiKey` exists, active): zero credits deducted.
  User pays the provider directly. Errors get friendlier sanitization
  (`is_byok=True` at [`workers/tasks.py:388`](../../backend/app/workers/tasks.py)).
- **Org agent**: deducted from the org pool via a conditional
  `UPDATE organizations SET credits = credits - cost WHERE credits >= cost
  RETURNING credits` — the `UPDATE...RETURNING` removes any TOCTOU window
  ([`workers/tasks.py:251`](../../backend/app/workers/tasks.py)).
- **Personal**: same conditional update against `users.credits`.

The reservation is a `CreditTransaction` row of `type="reservation"`. On
success it upgrades to `"deduction"` in place
([`workers/tasks.py:369`](../../backend/app/workers/tasks.py)). On failure
`_release_credits` refunds and flips the row to `"refund"` with
idempotency protection against double-refund.

A **monthly budget cap** is checked separately for personal non-BYOK runs
at [`workers/tasks.py:232`](../../backend/app/workers/tasks.py). If projected
monthly spend would exceed `UsageAlert.monthly_budget_limit`, the run fails
with `BUDGET_EXCEEDED` *before* any deduction.

---

## 10. Concurrency limits per tier

Enforced at [`runs.py:118`](../../backend/app/api/v1/runs.py):

| Tier        | Concurrent ACTIVE runs |
|-------------|------------------------|
| `free`      | 3                      |
| `pro`       | 10                     |
| `business`  | 100                    |

Count comes from `get_concurrent_limit(effective_tier)`. For org agents,
the **org tier** wins over the user's tier. The check is wrapped in a
`pg_advisory_xact_lock` keyed on the user ID — without it, two
simultaneous POSTs could both pass the count check. Exceeding returns
HTTP 429 `CONCURRENT_LIMIT_EXCEEDED`.

---

## 11. Rating

`PATCH /runs/{run_id}/rating` at
[`runs.py:778`](../../backend/app/api/v1/runs.py) accepts
`{"rating": -1 | 0 | +1}` (down / clear / up). Only `TERMINAL` runs are
rateable (else 400 `RUN_NOT_COMPLETE`). Rate-limited via
`run_rating_rate_limit`. Ratings feed the agent quality dashboard — the
partial index `idx_runs_agent_rated` keeps the lookup cheap.

---

## 12. Trace export

- **`GET /runs/{run_id}/trace`** — debug JSON for `debug=true` runs.
  Returns secret-redacted per-step debug blocks plus step metrics. Used by
  the developer playground and `/admin` agent inspection UI.
- **`GET /runs/{run_id}/export?format=markdown|json`** — public-facing
  export of any terminal run ([`runs.py:894`](../../backend/app/api/v1/runs.py)).
  `_render_markdown` includes status, tokens, cost, full step output, tool
  inputs (JSON-fenced), tool results, and the final answer.

Both are user-scoped — you can only export your own runs.

---

## 13. Full run lifecycle (sequence diagram)

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant API as FastAPI
    participant DB as Postgres
    participant W as Celery worker
    participant R as Redis pub/sub
    participant L as LLM

    C->>API: POST /agents/{id}/run
    API->>DB: select_model + credit + advisory lock + count
    alt limits OK
        API->>DB: INSERT runs (PENDING)
        API->>W: run_agent_task.delay(run_id)
        API-->>C: 201 {run_id, status: pending}
    else
        API-->>C: 402 / 429
    end

    C->>API: WS /runs/{id}/ws (bearer.JWT)
    API->>R: SUBSCRIBE run:{run_id}

    W->>DB: load run + agent + user
    W->>DB: reserve credits (conditional UPDATE)
    W->>DB: status=RUNNING
    W->>R: emit status_change
    R-->>C: status_change

    loop step 1..max_steps
        W->>L: stream LLM call
        L-->>W: text deltas + response
        W->>R: emit text_delta / tool_call / tool_result
        R-->>C: events
    end

    W->>DB: status=SUCCESS, result, steps, tokens
    W->>DB: CreditTransaction → "deduction"
    W->>DB: AgentMemory + ChromaDB embedding
    W->>DB: COMMIT
    W->>R: emit done (AFTER commit)
    R-->>C: done
    W->>W: cleanup uploads + notify + webhook
```

The `done` event is published **after** the DB commit at
[`workers/tasks.py:410`](../../backend/app/workers/tasks.py). Pre-commit
emission caused a race where chat UIs re-fetching on `done` saw an empty
assistant message — the order is load-bearing.

---

## 14. API reference

All endpoints in [`backend/app/api/v1/runs.py`](../../backend/app/api/v1/runs.py).

| Method | Path                                | Purpose                                         | Required scope    |
|--------|-------------------------------------|-------------------------------------------------|-------------------|
| POST   | `/agents/{id}/run`                  | Create run (JSON)                               | `runs:create`     |
| POST   | `/agents/{id}/run/upload`           | Create run with file attachments (multipart)    | `runs:create`     |
| POST   | `/agents/{id}/sandbox`              | Throwaway playground run (no credits)           | authenticated     |
| GET    | `/agents/{id}/sandbox/remaining`    | Remaining sandbox quota in current window       | authenticated     |
| GET    | `/runs`                             | Cursor-paginated list with status/agent filters | `runs:read`       |
| GET    | `/runs/{id}`                        | Single run details (full payload)               | `runs:read`       |
| GET    | `/runs/{id}/trace`                  | Debug trace JSON (debug-mode runs only)         | authenticated     |
| GET    | `/runs/{id}/export?format=md\|json` | Markdown or JSON export of a terminal run       | `runs:read`       |
| POST   | `/runs/{id}/rerun`                  | Clone a failed/timed-out run                    | `runs:create`     |
| PATCH  | `/runs/{id}/rating`                 | Set rating to -1 / 0 / +1                       | authenticated     |
| WS     | `/runs/{id}/ws`                     | Live event stream from Redis pub/sub            | `bearer.` subproto|
| WS     | `/runs/sandbox/{sbx_id}/ws`         | Live stream for a sandbox execution             | `bearer.` subproto|

---

## 15. Common errors

Every error response uses the envelope `{"detail": {"code": "...", "message": "..."}}`.

| Code                        | HTTP | Source                                                                                                | Recovery                                                                |
|-----------------------------|------|-------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------|
| `INSUFFICIENT_CREDITS`      | 402  | [`runs.py:99`](../../backend/app/api/v1/runs.py), [`tasks.py:287`](../../backend/app/workers/tasks.py) | Top up credits, add BYOK key, or switch to an org agent with a pool.    |
| `CONCURRENT_LIMIT_EXCEEDED` | 429  | [`runs.py:118`](../../backend/app/api/v1/runs.py)                                                     | Wait for an active run to complete; upgrade tier.                       |
| `IMAGE_LIMIT_EXCEEDED`      | 403  | [`runs.py:206`](../../backend/app/api/v1/runs.py), [`runs.py:401`](../../backend/app/api/v1/runs.py)  | Reduce image count or upgrade tier.                                     |
| `IMAGE_SIZE_EXCEEDED`       | 403  | [`runs.py:230`](../../backend/app/api/v1/runs.py)                                                     | Compress / resize images under the tier cap.                            |
| `BUDGET_EXCEEDED`           | —    | [`tasks.py:238`](../../backend/app/workers/tasks.py)                                                  | Raise the cap in *Settings → Usage Alerts*; wait for next month.        |
| `TOOL_TIMEOUT` / runtime    | —    | tool implementations, surfaced via engine RuntimeError                                                | Retry; check tool-specific configuration / external service health.     |
| `BYOK_ERROR`                | —    | [`tasks.py:220`](../../backend/app/workers/tasks.py)                                                  | Re-add the BYOK key in Settings — encrypted blob is unreadable.         |
| Engine `TimeoutError`       | —    | `asyncio.wait_for(_loop(), TIMEOUT_SECONDS=120s)` at [`engine.py:623`](../../backend/app/core/engine.py) | Re-run via `POST /runs/{id}/rerun`; reduce task scope.                |
| `MAX_TOOL_CALLS` exceeded   | —    | [`engine.py:448`](../../backend/app/core/engine.py)                                                   | Lower max_steps; review agent for tool-call loops.                      |
| `RUN_NOT_FAILED`            | 400  | [`runs.py:388`](../../backend/app/api/v1/runs.py)                                                     | Only ERROR / TIMEOUT runs are eligible for rerun.                       |

The `error_message` field on the persisted run is **always
user-facing-safe** — filtered through `sanitize_error` at
[`tasks.py:388`](../../backend/app/workers/tasks.py), which strips
provider stack traces, API keys, and internal hostnames. The raw
exception is only ever written to logs.

---

## Related docs

- [`docs/architecture/streaming.md`](../architecture/streaming.md) — worker → browser event pipeline.
- [`docs/architecture/data-model.md`](../architecture/data-model.md) — full schema + indexes.
- [`docs/PRICING.md`](../PRICING.md) — credit costs per model and tier.
