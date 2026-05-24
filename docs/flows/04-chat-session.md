# Chat Session — Multi-turn Conversation with Image

## Purpose

Chat Mode wraps the single-shot run flow into a stateful conversation. The
user picks an agent, opens or creates a `chat_sessions` row, sends messages
(text and/or images), and watches the assistant stream back. Internally each
user turn still creates a `runs` row and runs the same engine — the chat
layer just glues together the user message, the assistant placeholder, the
prior history, and the rollup statistics on the session.

This flow has two specifically called-out behaviours worth knowing: the
empty-session dedup in the UI (a fresh `+ New conversation` reuses the
existing empty session instead of creating another) and a recently-fixed
history-exclusion bug where the in-flight user message was being included in
the engine history, causing image attachments to be ignored by vision models.

## Actors

- **User** — viewing `/agents/{id}` on the Chat tab
- **Frontend** — Chat composables, `SessionList.vue`, message composer,
  `useChatWebSocket`
- **API** — chat router at `/api/v1/chat/sessions/*` and
  `/api/v1/agents/{id}/chat/sessions`
- **Celery worker** — `run_chat_message_task` consuming the `run_agent`
  queue
- **Redis** — pubsub channel `run:{run_id}` shared with the regular run
  flow
- **Postgres** — `chat_sessions`, `chat_messages`, `runs`
- **Provider** — same vision-capable LLM selected by `llm_router`

---

## Happy path

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant UI as Chat tab (Vue)
    participant API as POST /chat/sessions/{id}/messages/upload
    participant DB as Postgres
    participant Q as Celery
    participant W as run_chat_message_task
    participant R as Redis Pub/Sub
    participant WS as GET /chat/sessions/{id}/ws/{run_id}
    participant E as AgentEngine

    U->>UI: Open Chat tab; click "+ New conversation"
    UI->>API: POST /agents/{id}/chat/sessions {title: ""}
    API->>DB: INSERT chat_sessions (message_count=0, title="New conversation")
    API-->>UI: 201 {data: session}
    U->>UI: Type message + drop image into composer
    UI->>API: POST /chat/sessions/{sid}/messages/upload (multipart)
    Note over API: Same tier image limits as /run/upload
    API->>DB: INSERT chat_messages (role=user, sequence=N)
    API->>API: _preflight_and_create_run(auto_dispatch=False)
    API->>DB: INSERT runs (status=pending, attachments)
    API->>DB: INSERT chat_messages (role=assistant, sequence=N+1, content="", run_id)
    API->>DB: UPDATE chat_sessions SET message_count, last_message_at
    API->>Q: run_chat_message_task.delay(assistant_msg.id)
    API-->>UI: 201 {user_message, assistant_message, run_id}

    UI->>WS: open /chat/sessions/{sid}/ws/{run_id}
    WS->>DB: verify session ownership + run<->message link
    WS->>R: SUBSCRIBE run:{run_id}

    Q->>W: deliver assistant_msg.id
    W->>DB: SELECT chat_message + run
    W->>DB: SELECT chat_messages WHERE sequence < N (prior turns ONLY)
    W->>E: engine.run(history=[...prior turns], run=run)
    E->>R: PUBLISH step_start, text_delta..., done
    R-->>WS: forward to UI; UI shows "Thinking" -> token stream

    W->>DB: UPDATE runs (status=success, result, tokens, cost)
    W->>DB: _finalize_chat_message: UPDATE chat_messages SET content=result
    W->>DB: UPDATE chat_sessions SET message_count++, total_tokens+=, total_cost+=
    W->>R: PUBLISH done (AFTER commit)
    WS-->>UI: done event; UI refetches session
    UI-->>U: streaming bubble replaced with persisted assistant message
```

## Step-by-step narrative

**Session creation with empty-session dedup.** Clicking "+ New conversation"
ideally calls `POST /agents/{id}/chat/sessions`. The Chat UI, however,
checks the current session list for an existing session with
`message_count === 0` and reuses it — without dedup, users who click the
button repeatedly without sending a message would leave a trail of empty
sessions cluttering the sidebar. The newly-created session has
`title="New conversation"`; the first user message replaces it via
`_auto_title` (first 60 chars of content, ellipsised). The `SessionList.vue`
component (modified in `46fc6cb perf(chat): debounce the SessionList local
filter`) debounces the local search box and tracks the active session via
`useState`.

**Message send with image.** The composer collects the text and any pasted
or dropped images. With files it posts to
`POST /chat/sessions/{id}/messages/upload` (multipart); without files the
JSON `POST /chat/sessions/{id}/messages` is used. Both paths flow through
`_send_message_core` (`chat.py:253`), which does the heavy work in a single
transaction:

1. Loads the session and verifies ownership.
2. Computes `next_seq = max(sequence)+1` over the session's messages.
3. Inserts the user `ChatMessage` (`sequence=N`) with the attachments JSON.
4. If this is the first user message, sets `session.title = _auto_title(...)`.
5. Calls `_preflight_and_create_run(..., auto_dispatch=False)`. The
   `auto_dispatch=False` is critical — without it, both `run_agent_task`
   AND `run_chat_message_task` would fire for the same `runs` row, causing
   the engine to run twice, double-charging credits and producing two
   assistant messages.
6. Inserts the assistant `ChatMessage` (`sequence=N+1`, `content=""`,
   `run_id=run.id`) as a placeholder.
7. Bumps `session.message_count` and `session.last_message_at`.
8. Commits, then `run_chat_message_task.delay(assistant_msg.id)`.

**WS subscribe.** The frontend opens
`useChatWebSocket(sessionId, runId)` (`useWebSocket.ts:52`) which targets
`/chat/sessions/{id}/ws/{run_id}`. Auth and the underlying transport are
the same as the regular run WS, but the join query also verifies the run
belongs to a chat message inside the session — preventing replay attacks
where someone with a valid JWT tries to subscribe to a foreign run via the
chat endpoint. The actual subscription target is the same
`run:{run_id}` Redis channel.

**Worker: history assembly + the bug fix.** `run_chat_message_task`
(`tasks.py:2722`) loads the assistant `ChatMessage`, reads its `run_id`, then
calls `_build_chat_history(session_id, before_sequence=msg.sequence - 1)`.
Note the `-1`: prior commits to this code had `< msg.sequence`, which
included the user message we're currently answering. That sounded
right but broke vision: the engine receives `history=[..., user_text]`
**and** separately `run.task = user_text + image attachment block`. Vision
providers got two user messages, the latter with the image, and responded
as if the image weren't there because the duplicate text-only copy was the
latest one in the rendered conversation. The fix excludes the current user
message; the engine re-injects it via `run.task` + `run.attachments` and
`_build_message_with_attachments` (`engine.py:682`) builds the multimodal
block correctly. After truncation (`truncate_chat_history`) the history is
handed to `_execute(run_id, history=..., chat_message_id=...)`.

**Engine + finalisation.** The engine selects a vision-capable model when
images are present, recalls memories + KB chunks, and streams the response.
On completion `_finalize_chat_message` (`tasks.py:2641`) copies
`run.result` into `chat_messages.content`, sets `tokens` / `cost`, and
**atomically increments** the session rollup with an SQL `UPDATE … SET
message_count = message_count + 1` — Python read-modify-write would lose
increments under concurrent assistant turns on the same session.

**Done after commit.** Another recent fix: `done` is published **after**
`db.commit()` (commit `a08d10c fix(chat): emit done after commit and add
thinking/tool timeline UX`). Previously a chat UI that refetched the
session on `done` could see the still-empty assistant message and render a
blank bubble until the user manually refreshed. Now the order is committed
→ emit done → WS forwards → UI refetches → persisted message renders.

## Files involved

- Session CRUD: `backend/app/api/v1/chat.py:83` (create), `chat.py:152`
  (detail), `chat.py:181` (rename), `chat.py:198` (delete)
- Message send: `backend/app/api/v1/chat.py:253` (`_send_message_core`),
  `chat.py:335` (JSON), `chat.py:361` (upload)
- Chat WS: `backend/app/api/v1/chat.py:466`
- Worker: `backend/app/workers/tasks.py:2722`
  (`run_chat_message_task`), `tasks.py:2685` (`_build_chat_history` — the
  fixed exclusion logic), `tasks.py:2641` (`_finalize_chat_message`)
- Engine multimodal: `backend/app/core/engine.py:682`
  (`_build_message_with_attachments`)
- Frontend WS: `frontend/app/composables/useWebSocket.ts:52`
- Frontend sessions: `frontend/app/queries/useChat.ts`,
  `frontend/app/components/chat/SessionList.vue`

## Error paths

- **Empty content** — multipart endpoint 422s with `INVALID_CONTENT` if
  the message body trims to empty.
- **Too many / oversize images** — same tier validation as
  `/run/upload`; files are deleted on rejection.
- **Insufficient credits / concurrency** — `_preflight_and_create_run`
  rejects with 402/429 before the assistant placeholder is inserted, so
  the UI never sees a phantom empty bubble.
- **Worker failure mid-stream** — engine exception is caught in
  `_execute_inner`; run goes to `error`, `_finalize_chat_message` writes
  `msg.error = "<sanitised>"` and `msg.content = ""`, and the UI renders
  the error inside the assistant bubble.
- **WS closed before done** — UI keeps the run_id and lets the user retry
  the WebSocket connection; on reconnect, if the run is already terminal,
  the WS immediately emits a synthetic `done` so the UI catches up.
- **History truncation** — `truncate_chat_history` drops the oldest turns
  if estimated tokens exceed budget. The user only notices that the agent
  has "forgotten" something from many turns ago.

## Observability

- Logs: `chat_session_created`, `chat_session_deleted`,
  `chat_message_finalize_failed`, `chat_message_missing_or_no_run`.
- Correlation: the worker sets `request_id_var = run-{run_id}` (same
  scheme as regular runs).
- Debugging "blank assistant message": query
  `SELECT id, sequence, role, length(content), run_id FROM chat_messages
  WHERE session_id='...'`. If the assistant row has `content=''` and the
  linked `runs.status='success'`, `_finalize_chat_message` didn't fire —
  look for `chat_message_finalize_failed` in worker logs.
- The dedup of empty sessions is frontend-only; if multiple empty sessions
  appear on the server side, it's because the user opened multiple tabs
  before sending anything.
