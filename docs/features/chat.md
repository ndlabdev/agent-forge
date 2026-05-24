# Chat Sessions

Multi-turn, stateful conversation between a user and an agent. Each user
message creates a `Run` that the worker processes, and the resulting assistant
text is written back into a `ChatMessage` row pinned to the session by sequence
number. The endpoints are thin — concurrency, credit reservation, BYOK
decryption, and streaming all reuse the `engine.py` / `runs.py` /
`workers.tasks` code paths used by one-shot runs. Chat adds session
bookkeeping, a history builder, and a WebSocket keyed on `(session_id, run_id)`.

## 1. Purpose

Chat sessions let the user have a continuing back-and-forth with a single
agent instead of issuing one-shot runs that forget context between calls. The
conversation is **stateful on the server** — every turn is persisted, the
session keeps rolled-up token and cost counters, and the next assistant turn
sees a truncated copy of all earlier turns in its prompt. A page refresh
replays the same conversation.

A session is bound to exactly one agent. Tools, model, and system prompt are
resolved per turn, so editing the agent mid-conversation takes effect on the
next message. The same tier limits, concurrency caps, and credit gates that
protect `/runs` also protect chat.

## 2. Data model

Two tables, both in `backend/app/models/chat.py`:

**`chat_sessions`** — one row per conversation.

| Column | Notes |
|---|---|
| `id` | UUID primary key |
| `agent_id`, `user_id` | FKs, `ON DELETE CASCADE` |
| `title` | Auto-derived from the first user message if not supplied |
| `message_count` | Rollup, incremented atomically in SQL on assistant finalize |
| `total_tokens` | Rollup, sum of assistant-turn tokens |
| `total_cost` | `DECIMAL(10,6)` rollup, summed from per-message cost |
| `last_message_at` | For recency sort in the sidebar |
| `created_at`, `updated_at` | Timestamps |

Rollups let the sidebar render without a `JOIN COUNT/SUM`. They are updated
in `_finalize_chat_message` via atomic `UPDATE … SET col = col + n`
(`backend/app/workers/tasks.py:2673`) rather than read-modify-write, so two
turns finalising concurrently on one session can't drop an increment.

**`chat_messages`** — one row per turn (user or assistant).

| Column | Notes |
|---|---|
| `id` | UUID primary key |
| `session_id` | FK, `ON DELETE CASCADE` |
| `sequence` | Monotonic int per session, computed via `MAX(sequence)+1` |
| `role` | `user`, `assistant`, or `system` |
| `content` | Text body; assistant rows start empty and get back-filled |
| `attachments` | `JSONB` array of saved-file descriptors (user turns only) |
| `run_id` | Nullable FK to the assistant turn's `Run` (`ON DELETE SET NULL`) |
| `tokens`, `cost` | Per-message accounting (assistant turns) |
| `error` | Truncated error string when the run fails |

The `(session_id, sequence)` index drives ordered playback; the `run_id`
index lets the WS endpoint go Run → ChatMessage → session for ownership
checks. `content` and `attachments` are independent — image bytes live in
`attachments`, never duplicated into `content`.

## 3. Creating a session

```http
POST /agents/{agent_id}/chat/sessions
{ "title": "optional" }
```

Verifies agent ownership via `get_owned_agent`, inserts an empty
`ChatSession`, and returns it with the agent's name attached. No `ChatMessage`
rows are created up front — the session is born empty and is only "real" once
the first message is sent.

The frontend avoids spawning a fresh empty session per "New conversation"
click. `SessionList.vue` computes `emptySession` as the newest session with
`message_count === 0`; `onNew()` reuses it if found, and only calls the
create mutation otherwise. This keeps the sidebar from filling with empty
placeholders on repeated clicks.

## 4. Sending a message — JSON path

```http
POST /chat/sessions/{session_id}/messages
{ "content": "hello", "attachments_run_id": "optional" }
```

`_send_message_core` (`backend/app/api/v1/chat.py:253`) runs in a single
transaction:

1. Verify session ownership.
2. `SELECT COALESCE(MAX(sequence), 0) + 1` → `next_seq`.
3. Insert the `user_msg` at `next_seq`.
4. If `message_count == 0`, set the session title from the first line
   (`_auto_title`, truncated to 60 chars).
5. `_preflight_and_create_run(..., auto_dispatch=False)` — reuses the same
   helper as `/runs`, but skips Celery dispatch because chat owns its own
   worker task and we don't want the engine to run twice.
6. Insert the `assistant_msg` placeholder at `next_seq + 1` with empty content
   and `run_id` set to the new Run.
7. Bump `message_count` and `last_message_at` on the session.
8. Commit, refresh all three rows.
9. `run_chat_message_task.delay(assistant_msg.id)` queues the worker.

Response shape is `{user_message, assistant_message, run_id}`. The client
uses `run_id` to open the streaming WebSocket and gets back the finalised
user message and the assistant placeholder for immediate rendering.

`attachments_run_id` is an optional pointer to a prior one-shot Run owned by
the same user — its `attachments` list is copied onto the new turn so users
can re-use files without re-uploading.

## 5. Sending a message — multipart path

```http
POST /chat/sessions/{session_id}/messages/upload
Content-Type: multipart/form-data
content=…&files=…&files=…
```

For first-time uploads inside chat. Mirrors `/agents/{id}/run/upload`: same
tier-aware image limits, same MIME allowlist, same on-disk layout. The image
limits come from `get_image_limits(tier)`:

| Tier | `max_images` per message | `max_image_size_mb` |
|---|---|---|
| `free` | 1 | 5 |
| `pro` | 5 | 10 |
| `business` | 10 | 20 |

Endpoint flow:

1. Strip and validate `content` is non-empty.
2. Verify session ownership cheaply before touching disk.
3. Reject if `len(files) > UPLOAD_MAX_FILES_PER_RUN`.
4. Pre-generate a UUID `run_id` so the storage directory matches the actual
   `Run.id` (keeps `delete_run_files` consistent with one-shot uploads).
5. For each file: `save_upload(user_id, run_id, file)`; if the saved file is
   an image and exceeds the per-tier size cap, delete the partial directory
   and return `IMAGE_SIZE_EXCEEDED`.
6. Hand off to `_send_message_core(..., run_id=run_id)`. If anything raises
   (insufficient credits, concurrency cap), the orphaned upload directory is
   cleaned up.

Errors use codes the frontend recognises: `IMAGE_LIMIT_EXCEEDED`,
`IMAGE_SIZE_EXCEEDED`, `TOO_MANY_FILES`, `NO_FILES`, `UPLOAD_ERROR`.

## 6. Worker flow

`run_chat_message_task` (`backend/app/workers/tasks.py:2715`) is a Celery task
that runs the assistant turn for one placeholder `ChatMessage`:

1. Load the `ChatMessage` by id; bail if it's missing a `run_id` (shouldn't
   happen, defensive only).
2. Call `_build_chat_history(db, msg.session_id, msg.sequence - 1)` to fetch
   every earlier message ordered by `sequence ASC`. Skips empty content.
3. `truncate_chat_history(history_raw)` to fit into the token budget (see §10).
4. `_execute(msg.run_id, history=history, chat_message_id=message_id)` runs the
   engine. `_execute` is the shared one-shot runner — chat mode just passes
   `history` (the engine prepends those messages to the model conversation)
   and `chat_message_id` (the engine uses it to call `_finalize_chat_message`
   inside the same transaction).

The task auto-retries on `ConnectionError`/`OSError` with exponential backoff
(max 3); model-level retries are handled inside the engine.

## 7. Why the current user message is excluded from history

`_build_chat_history` filters with `sequence < msg.sequence - 1`, which means
**both** the assistant placeholder (at `N+1`) and the current user message
(at `N`) are excluded. The current user content is delivered to the engine
through `run.task` (text) and `run.attachments` (files), and the engine
injects it as the final user turn itself.

If we left the user message in `history` it would appear **twice** in the
prompt: once as a plain text message at the end of `history`, then again with
its image blocks attached when the engine appends its own copy. For text-only
turns this is just wasteful; for image uploads it's a correctness bug. The
text-only first occurrence is closer to the response, so vision models would
"see" a text-only user message asking about an image but never reach a
message with actual image bytes attached. The symptom was the model
confidently replying *"I cannot see any image"* even though the file was
uploaded successfully.

Fixed in commit `a08d10c`; the docstring on `_build_chat_history` calls this
out as a load-bearing invariant.

## 8. The chat-only commit-then-emit race fix

The engine's outer loop used to emit the `done` event before committing the
final DB write. For one-shot runs this is fine — the client subscribed to
`/runs/{id}/ws` reads the result from the WS payload directly. For **chat**
runs the client doesn't read the WS payload; on `done` it triggers a TanStack
Query `refetch()` of the session, which re-reads the assistant `ChatMessage`
from Postgres. If `done` fired pre-commit the refetch could see the empty
placeholder, render a blank bubble, and stay blank until the user hit F5.

The fix in `engine.py` is the explicit ordering at lines 397–410:

```python
if chat_message_id:
    await _finalize_chat_message(db, chat_message_id, run)
await db.commit()
# Emit done AFTER commit so refetches see the persisted content.
await emit("done", done_event)
```

`ChatArea.vue` mirrors this contract — it keeps the streaming bubble visible
until `refetch()` returns, so there's no flicker between "streaming bubble
disappears" and "persisted bubble appears".

## 9. Streaming UX

After the POST returns, `ChatArea.vue` calls `attachWs(run_id)` which opens
`/chat/sessions/{session_id}/ws/{run_id}` (the WS endpoint authenticates via
`Sec-WebSocket-Protocol: bearer.<JWT>` or `?token=` and confirms the run
belongs to a message in this session). The WS endpoint subscribes to the same
`run:{run_id}` Redis channel the engine publishes to, so chat reuses the
one-shot event stream verbatim.

`StreamingMessage.vue` consumes those events and renders, in priority order:

- **Tool timeline** — a list of `{name, status}` rows folded from `tool_call`
  and `tool_result` events, keyed by `step:name`. Icons: spinner while
  running, green check on success, red `circle-x` on `ok: false`.
- **Text bubble** — only rendered once any `text_delta` has arrived. The
  bubble runs `renderMarkdown` over the accumulated text and appends a
  blinking `▋` cursor element.
- **Footer status** — `"Thinking…"` when no events yet, `"Using {tool}…"`
  while a tool is running with no text yet, `"Generating…"` once text is
  flowing. Suffixed with `· step N` when the engine has reported a step.

On `done`, `ChatArea.vue` awaits `refetch()`, then clears `streamingText` and
`streamingEvents`. The persisted assistant `ChatMessage` from the refetch
replaces the streaming bubble seamlessly. `MessageList.vue` coalesces all
scroll triggers through `requestAnimationFrame` so the four watchers firing
on the same token (`text`, `events.length`, `isStreaming`, `messages.length`)
only schedule one scroll-to-bottom per frame.

The empty-while-pending assistant row is hidden from the message list with
`messages.filter(m => m.role !== 'assistant' || m.content || m.error)` so the
streaming bubble (rendered by `StreamingMessage.vue`) is the only visible
in-progress UI element.

## 10. History truncation

`truncate_chat_history` in `engine.py` (`_CHAT_RECENT_TURNS_FULL`,
`_CHAT_OLD_TURN_MAX_CHARS`, `_CHAT_MAX_HISTORY_TOKENS`) applies a three-stage
budget:

1. **Keep the last 10 turns** intact, regardless of size.
2. **Compress older turns** to 400 chars total, splicing the head and tail
   with `" [...] "` in the middle. Structured (non-string) content is left
   alone — that path is only used when the engine has pre-shaped content
   blocks, which chat history doesn't produce.
3. **Drop from the oldest end** one turn at a time until the estimated total
   is under 30 000 tokens. The 30k budget is intentionally well under the
   model's context window — it reserves room for the new user message, the
   system prompt, tool definitions, and tool results streamed in during the
   turn.

## 11. Full chat turn — sequence diagram

```mermaid
sequenceDiagram
    autonumber
    participant UI as ChatArea.vue
    participant API as FastAPI<br/>/chat/sessions/{id}/messages
    participant DB as Postgres
    participant Q as Celery
    participant W as run_chat_message_task
    participant E as engine._execute
    participant R as Redis<br/>run:{run_id}
    participant WS as Chat WS endpoint

    UI->>API: POST content (+ files)
    API->>DB: INSERT user_msg @ seq N
    API->>DB: _preflight_and_create_run<br/>(auto_dispatch=False)
    API->>DB: INSERT assistant_msg @ seq N+1 (run_id)
    API->>DB: bump message_count, last_message_at
    API->>DB: COMMIT
    API->>Q: run_chat_message_task.delay(msg.id)
    API-->>UI: {user_message, assistant_message, run_id}
    UI->>WS: open ws://…/chat/sessions/{id}/ws/{run_id}
    WS->>R: SUBSCRIBE run:{run_id}

    Q->>W: dispatch
    W->>DB: SELECT history (sequence < N)
    W->>W: truncate_chat_history
    W->>E: _execute(run_id, history, msg.id)
    loop streaming
        E->>R: PUBLISH text_delta / tool_call / tool_result
        R-->>WS: forward event
        WS-->>UI: ws.send_text
    end
    E->>DB: _finalize_chat_message<br/>(msg.content, rollups)
    E->>DB: COMMIT
    E->>R: PUBLISH done
    R-->>WS: forward done
    WS-->>UI: done event
    UI->>API: GET /chat/sessions/{id} (refetch)
    API-->>UI: persisted assistant message
    UI->>UI: clear streaming bubble
```

## 12. API reference

| Method | Path | Scope | Purpose |
|---|---|---|---|
| `POST` | `/agents/{agent_id}/chat/sessions` | `chat:create` | Create empty session |
| `GET` | `/agents/{agent_id}/chat/sessions` | `chat:read` | List sessions for an agent (cursor on `updated_at`) |
| `GET` | `/chat/sessions/{session_id}` | `chat:read` | Session detail + most recent N messages |
| `PATCH` | `/chat/sessions/{session_id}` | `chat:update` | Rename session |
| `DELETE` | `/chat/sessions/{session_id}` | `chat:delete` | Delete session and all messages |
| `GET` | `/chat/sessions/{session_id}/messages` | `chat:read` | Cursor-paginated message list (`before_sequence`) |
| `POST` | `/chat/sessions/{session_id}/messages` | `runs:create` | Send text-only user message |
| `POST` | `/chat/sessions/{session_id}/messages/upload` | `runs:create` | Send user message + files |
| `WS` | `/chat/sessions/{session_id}/ws/{run_id}` | (token) | Stream assistant events for a turn |

Both message-send endpoints share the `run_rate_limit` dependency, so chat
sends count against the same per-user rate limit as one-shot runs.

## 13. Limitations

- **Past turns are text-only in history.** `_build_chat_history` returns
  `{role, content}` only — `attachments` are dropped. If turn 1 uploads an
  image and turn 5 asks *"what was in that image?"*, the model sees the
  turn-1 text but not the image bytes. Mitigation: re-upload the image, or
  describe it inline.
- **No replay of older runs.** Once a Run is terminal, the WS sends one
  `done` event with the final result and closes. Tool timelines and
  reasoning steps from completed turns are not reconstructed — only the
  `ChatMessage.content` string survives.
- **No fork or branch.** Sequence numbers are linear; you can't rewind to
  turn 3 and try a different reply.
- **No cross-session memory.** Each session is independent — only in-session
  history is replayed.
- **Title is set once.** Auto-titling runs on the first user message;
  subsequent renames must go through `PATCH /chat/sessions/{id}`.
- **Compression is character-based, not semantic.** Older turns over 400
  chars are head+tail spliced and can split code blocks mid-token —
  acceptable given the 10-turn full-fidelity recent window.
