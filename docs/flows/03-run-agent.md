# Run an Agent

## Purpose

A "run" is one execution of an agent against a free-form task, optionally
with file attachments. The user fires a run from the agent detail page, the
backend reserves credits and inserts a `runs` row, a Celery worker actually
calls the LLM and tools while emitting streaming events through Redis Pub/Sub,
and the browser receives those events over a WebSocket and renders thinking
indicators, tool calls, and the streaming response text. On completion the
backend commits the final state and emits a terminal `done` event so the UI
can refetch the persisted row.

This is the most performance- and reliability-sensitive flow in AgentForge.
Almost every subsystem touches it: rate limits, credits, BYOK keys, concurrent
limits, knowledge bases, memories, tools, providers, streaming, attachments,
audit. The two-process split (API request returns immediately, worker does
the heavy lifting) is what keeps the request layer responsive at scale.

## Actors

- **User** — viewing `/agents/{id}` on the Run tab
- **Frontend** — Vue components, `useCreateRun`/`useRunWebSocket` composables
- **API** — `POST /agents/{id}/run` or `POST /agents/{id}/run/upload`,
  WebSocket `GET /runs/{run_id}/ws`
- **Celery worker** — `run_agent_task` consuming the `run_agent` queue
- **Redis** — credit reservation pubsub channel `run:{run_id}`, rate limit
  buckets, JWT blacklist
- **Postgres** — `runs`, `agents`, `users`, `credit_transactions`,
  `agent_memories`
- **Provider** — OpenAI / Anthropic / Google / Mistral / etc., selected by
  `llm_router.select_model`
- **ChromaDB** — memory + KB recall during engine setup

---

## Happy path

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant UI as /agents/{id} (Vue)
    participant API as POST /agents/{id}/run[/upload]
    participant DB as Postgres
    participant Q as Celery (broker=Redis)
    participant W as run_agent_task worker
    participant R as Redis Pub/Sub
    participant P as LLM Provider
    participant WS as GET /runs/{run_id}/ws

    U->>UI: Enter task + (optional) files, click Run
    UI->>API: POST .../run/upload (multipart) or .../run (JSON)
    API->>API: _preflight_and_create_run: tier, model, cost, BYOK?
    API->>DB: SELECT users.credits / orgs.credits
    API->>DB: pg_advisory_xact_lock(user_id); SELECT count(active runs)
    API->>DB: INSERT runs (status=pending, attachments)
    API->>Q: run_agent_task.delay(run.id)
    API-->>UI: 201 {data: {id: run_id, status: pending}}
    UI->>WS: open /runs/{run_id}/ws (Sec-WebSocket-Protocol: bearer.<JWT>)
    WS->>DB: verify ownership; if already terminal, emit done + close
    WS->>R: SUBSCRIBE run:{run_id}

    Q->>W: deliver run_id
    W->>DB: SELECT run, agent, user JOIN
    W->>DB: UPDATE users.credits -= cost (or org.credits) RETURNING balance
    W->>DB: INSERT credit_transactions (type=reservation)
    W->>DB: UPDATE runs SET status=running, started_at, timeout_at
    W->>R: PUBLISH run:{run_id} {event: status_change, status: running}
    R-->>WS: forward; WS->>UI emits status_change

    loop For each step (up to max_steps)
        W->>R: PUBLISH step_start
        W->>P: chat.completions (stream=true)
        P-->>W: text_delta chunks + tool_use blocks
        W->>R: PUBLISH text_delta / tool_call / tool_result
        R-->>UI: streaming bubble appended
    end

    W->>DB: UPDATE runs SET status=success, result, total_tokens, total_cost
    W->>DB: UPDATE credit_transactions SET type=deduction
    W->>DB: INSERT agent_memories (embedding stored in ChromaDB)
    W->>R: PUBLISH done {status: success, result: ...}
    R-->>WS: forward done; WS closes
    UI->>API: refetch GET /runs/{run_id}
    UI-->>U: Final result rendered
```

## Step-by-step narrative

**Click → preflight.** The frontend collects the task text and any files,
calls either `POST /agents/{id}/run` (JSON, no files) or
`POST /agents/{id}/run/upload` (multipart). On the upload path,
`run/upload` pre-generates the `run.id` so attachments are written to
`{UPLOAD_DIR}/{user_id}/{run_id}/...` and stays consistent with later cleanup
or rerun. `_preflight_and_create_run` (`runs.py:54`) is the choke point:

1. Resolves the effective tier (org tier if the agent is org-scoped, else
   user tier) and picks the model via `llm_router.select_model`. The router
   honours `agent.model_preference` if the tier allows it; otherwise it
   downgrades.
2. Looks up the credit cost. If the user has an active `user_api_keys` row
   for the provider, BYOK applies and we skip credit checks entirely.
3. With no BYOK, compares `available_credits >= credit_cost`; 402 if not.
4. Takes a Postgres advisory lock on the user ID and counts active runs.
   This closes the TOCTOU race where two parallel clicks both pass the
   check. Above `concurrent_limit` (tier-derived), 429.
5. Inserts the `runs` row with `status=pending`, the original task text,
   and the attachments JSON.
6. Calls `run_agent_task.delay(run.id)` — the row is committed first so the
   worker (a separate process) will find it.

**WebSocket subscribe.** The frontend opens
`useRunWebSocket(runId)` (`composables/useWebSocket.ts:44`) which wraps the
shared `useStreamWebSocket` and points to `/runs/{run_id}/ws`. Auth is via
the `Sec-WebSocket-Protocol: bearer.<JWT>` header (browser-safe; the legacy
`?token=` query param still works but logs the JWT to access logs).
`runs.py:1046` (`run_ws`) authenticates, verifies the run belongs to the
user, short-circuits if the run is already terminal (emits a synthetic
`done`), otherwise subscribes to the `run:{run_id}` Redis channel and
forwards JSON frames straight to the socket.

**Worker execution.** `run_agent_task` (`workers/tasks.py:121`) runs
`_execute_inner` (`tasks.py:136`). It is wrapped in an idempotency guard:
if the row is already in `RunStatus.TERMINAL` on retry, it re-emits the
terminal event and returns — important because the task is auto-retried on
`ConnectionError`/`OSError` and we MUST NOT re-deduct credits or re-call the
LLM. Credits are reserved atomically with a guarded `UPDATE … WHERE
credits >= cost RETURNING credits`; the returned row tells us the post-
deduction balance. A `credit_transactions` row is added with `type=
reservation`, marked `deduction` on success or refunded on failure via
`_release_credits`. The run row transitions to `running` and `started_at`,
`timeout_at` are set.

`AgentEngine.run` (`core/engine.py`) is the heart. It loads agent memories
and any attached KB chunks concurrently (`recall_kb` runs against
ChromaDB; failures are non-fatal — best-effort context), composes the
`effective_system` prompt with `<system_instructions>` + `<past_context>`
sections, and starts the step loop. Each step calls the provider in
streaming mode through `_call_with_streaming`, emits `text_delta` for every
chunk, emits `tool_call` / `tool_result` for tool invocations, and stops
on `end_turn` or hitting `max_steps`/`max_budget`. The chat history is
compressed when it gets large.

**Finalisation.** On success the worker writes the final `result`, `steps`
JSON, token counts, model used, duration, sets `completed_at`, and stores
the (task, result) pair as a long-term memory in ChromaDB + an
`agent_memories` row (used for future memory recall). The credit reservation
is converted to a confirmed deduction. The `done` event is emitted **after**
`db.commit()` — this fix (commit 0630caa "feat(models)...") prevents the
race where a WS client that refetches the run on `done` saw an unpersisted
empty result. The WS forwards `done` and closes.

**UI refresh.** The frontend, on receiving `done`, invalidates the run query
key (`useRun(runId)` via TanStack Query) which refetches `GET /runs/{run_id}`
and renders the persisted final state including step details, token counts,
and cost. Uploaded files (user attachments) are cleaned up async after
`done` (their content has already been injected into the prompt history);
tool-generated files persist for download.

## Files involved

- Preflight: `backend/app/api/v1/runs.py:54` (`_preflight_and_create_run`)
- JSON run: `backend/app/api/v1/runs.py:157` (`create_run`)
- Upload run: `backend/app/api/v1/runs.py:169` (`create_run_with_files`)
- Run WebSocket: `backend/app/api/v1/runs.py:1046` (`run_ws`)
- WS shared subscribe/forward: `backend/app/api/v1/runs.py:1013`
- Worker entry: `backend/app/workers/tasks/agent_run.py` (`run_agent_task`)
- Worker body: `backend/app/workers/tasks/agent_run.py` (`_execute_inner`); before / after the engine: `tasks/run_prepare.py`, `tasks/run_finish.py`
- Engine: `backend/app/core/engine/core.py` (`AgentEngine.run`), its loop `backend/app/core/engine/loop.py`
- KB recall: `backend/app/core/kb.py:137` (`recall_kb`)
- Frontend create + WS: `frontend/app/queries/useRuns.ts:128`,
  `frontend/app/composables/useWebSocket.ts:44`

## Error paths

- **Insufficient credits** — 402 `INSUFFICIENT_CREDITS` from
  `_preflight_and_create_run`. Worker has a second check (race against
  another concurrent run) that returns the same code and refunds nothing.
  UI shows a "Top up credits" CTA pointing at `/settings/billing`.
- **Concurrent limit exceeded** — 429 `CONCURRENT_LIMIT_EXCEEDED` from the
  advisory-lock-protected count. UI shows toast "Wait for current run to
  finish".
- **Model not vision-capable for image** — `select_model` is given
  `has_images=True`; if the requested preference is text-only the router
  downgrades to a vision-capable model in the same tier. If the tier has no
  vision model at all, the engine raises and the worker marks the run
  `error` with a sanitised message.
- **Image limits exceeded** — pre-flight count check returns 403
  `IMAGE_LIMIT_EXCEEDED`; per-image size check after persistence does the
  same with `IMAGE_SIZE_EXCEEDED`. Files are deleted on rejection.
- **Run timeout** — worker wraps engine in `asyncio.wait_for(...,
  timeout=TIMEOUT_SECONDS)`. On TimeoutError, status becomes `timeout`,
  credits are refunded, the WS emits `done {status: timeout}`.
- **Provider error** — worker catches the exception, sanitises it via
  `sanitize_error` (strips API keys / internal stack traces), refunds
  credits, emits `done {status: error}`. BYOK errors are NOT sanitised (the
  user owns the key and benefits from the real error).
- **WS auth failure** — 4401 close; UI shows reconnect indicator and tries
  to refetch.

## Observability

- Logs: `run_started`, `run_completed`, `run_failed`, `credits_reserved`,
  `insufficient_credits`, `execute_skipped`, `byok_decrypt_failed`,
  `budget_exceeded`.
- Correlation: `request_id_var` is set to `run-{run_id}` inside the worker
  so all log lines for a single run can be grepped together.
- Metrics: `task_duration_seconds{task="run_agent"}` histogram;
  `ws_active_connections` gauge for live WebSocket count.
- Debugging a stuck run: `SELECT id, status, started_at, timeout_at FROM
  runs WHERE id='...'`; if `status='running'` but `timeout_at < now()`, the
  worker died — manually mark `error` and credits-refund via admin tooling.
- Streaming silence: if the UI shows "connected" but no events arrive,
  check `redis-cli SUBSCRIBE run:{run_id}` from a backend pod — silence
  means the worker isn't publishing (most likely crashed or the provider
  call is hanging on retry).
