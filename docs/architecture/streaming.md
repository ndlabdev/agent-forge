# Real-Time Event Streaming

How AgentForge gets partial LLM output, tool-call activity, and approval
prompts from a Celery worker into a Vue component in under a second — and why
every piece of that pipeline exists.

---

## 1. Why streaming

A single agent run is rarely a single LLM call. A "modest" chat turn —
think, search the web, read a URL, think again, run some code, answer —
runs 30s of wall-clock easily, and complex multi-tool runs hit 60–90s.
Three options exist for handing that back to the browser:

1. **Synchronous HTTP** — the request hangs for 90s. ALBs, Cloudflare,
   `uvicorn --timeout-keep-alive`, and most corporate proxies close the
   socket somewhere between 30 and 60s. Even when it works, the user
   stares at a spinner with zero feedback.
2. **Long-polling** — cheap to build, but the delta-by-delta UX (partial
   text appearing word-by-word) is impossible without proper streaming,
   and you re-query Postgres on every poll.
3. **Push** — the worker fires structured events; the browser receives
   them as they happen. This is what AgentForge does.

The agent engine emits seven event types (text deltas, step boundaries,
tool calls, tool results, approval prompts, status transitions, done)
which the UI renders as a live timeline. The full delivery path is:

> Celery worker → Redis pub/sub → FastAPI WebSocket → Vue component

The rest of this doc walks through each hop, then covers three sharp edges
that bit us in production: a commit-vs-emit race, a cross-event-loop database
bug, and the WebSocket auth model.

---

## 2. Components

```mermaid
flowchart LR
    subgraph Worker["Celery worker process"]
      Engine[AgentEngine<br/>backend/app/core/engine.py]
      EmitFn[_make_emit closure<br/>backend/app/workers/tasks.py:108]
    end

    subgraph Redis["Redis (pubsub instance)"]
      Channel[(channel:<br/>run:{run_id})]
    end

    subgraph API["FastAPI process"]
      WS[WebSocket endpoints<br/>/runs, /chat, /workflows, /widget]
      Forwarder["_ws_subscribe_and_forward<br/>runs.py:1013"]
    end

    subgraph Browser["Browser"]
      Composable[useWebSocketBase<br/>frontend/.../useWebSocketBase.ts]
      ChatUI[MessageList.vue + ChatArea.vue]
    end

    Engine -- "_emit(event, data)" --> EmitFn
    EmitFn -- "PUBLISH run:{id}" --> Channel
    Forwarder -- "SUBSCRIBE run:{id}" --> Channel
    WS -- "ws.send_text(JSON)" --> Composable
    Composable -- "onMessage" --> ChatUI
```

Two pieces deserve emphasis:

- **The worker never talks to the browser directly.** It only publishes to
  Redis. This is what lets us scale the worker fleet horizontally and run
  multiple FastAPI replicas behind a load balancer — any backend that has the
  WS open just subscribes to the same channel.
- **Redis pub/sub is fire-and-forget.** It does not buffer. Section 11 covers
  what this means for late-connecting subscribers.

---

## 3. Event types

Every event the engine emits passes through the `_emit` closure at
[backend/app/core/engine.py:313](../../backend/app/core/engine.py#L313),
which forwards `(event, data)` to whatever the caller passed in. In the
worker that callable is `_make_emit` at
[backend/app/workers/tasks.py:108](../../backend/app/workers/tasks.py#L108),
which publishes JSON of the shape `{"event": "<name>", "data": {...}}` on
channel `run:{run_id}`.

| Event             | Emitted from                                             | Payload                                                                  |
|-------------------|----------------------------------------------------------|--------------------------------------------------------------------------|
| `status_change`   | `tasks.py:308`                                           | `{"status": "running"}`                                                  |
| `step_start`      | `engine.py:346`                                          | `{"step": int, "model": str}`                                            |
| `text_delta`      | `engine.py:212` (from `_call_with_streaming`)            | `{"step": int, "chunk": str}` — token-level fragment from the provider   |
| `tool_call`       | `engine.py:462`                                          | `{"step": int, "tool": str}`                                             |
| `tool_result`     | `engine.py:493`                                          | `{"step": int, "tool": str, "ok": bool}`                                 |
| `approval_needed` | `engine.py:577` (inside `_wait_for_approval`)            | `{"approval_id": str, "step": int, "tool": str, "input": dict}`          |
| `done`            | `tasks.py:410` (success / error / timeout)               | `{"status": "success" \| "error" \| "timeout", "result": str}`           |

Notes:

- `text_delta` is the only high-frequency event — one per token, batched by
  the provider SDK. Everything else is one per logical step.
- `approval_needed` is a soft-pause: the worker subscribes to
  `approval:{run_id}:{approval_id}` and blocks until the user responds via
  REST (or `approval_timeout` seconds elapse).
- `done` always fires last and is the signal subscribers use to close their
  WebSocket. The forwarder explicitly breaks the subscribe loop when it sees
  `event == "done"` ([runs.py:1033](../../backend/app/api/v1/runs.py#L1033)).

---

## 4. Backend WebSocket endpoints

There are six WS endpoints, all of which ultimately call the shared
`_ws_subscribe_and_forward` helper in
[runs.py:1013](../../backend/app/api/v1/runs.py#L1013).

| Path                                                  | File                                                                 | Auth model                                  |
|-------------------------------------------------------|----------------------------------------------------------------------|---------------------------------------------|
| `/api/v1/runs/{run_id}/ws`                            | [runs.py:1046](../../backend/app/api/v1/runs.py#L1046)               | Bearer JWT via `bearer.<jwt>` subprotocol or `?token=` query |
| `/api/v1/runs/sandbox/{sandbox_run_id}/ws`            | [runs.py:1090](../../backend/app/api/v1/runs.py#L1090)               | Bearer JWT + Redis-stored sandbox owner check |
| `/api/v1/chat/sessions/{session_id}/ws/{run_id}`      | [chat.py:466](../../backend/app/api/v1/chat.py#L466)                 | Bearer JWT; validates session + run ownership |
| `/api/v1/workflows/{workflow_run_id}/ws`              | [workflows.py:398](../../backend/app/api/v1/workflows.py#L398)       | Bearer JWT (query only, predates shared helper) |
| `/api/v1/widget/{widget_key}/ws/{run_id}`             | [widgets.py:320](../../backend/app/api/v1/widgets.py#L320)           | **No JWT.** Public widget key gates access  |
| `/api/v1/agents/{agent_id}/ab-tests/{test_id}/ws`     | [ab_testing.py:471](../../backend/app/api/v1/ab_testing.py#L471)     | Bearer JWT + ownership check                |

All authenticated endpoints share the same checks via `_ws_authenticate`
([runs.py:956](../../backend/app/api/v1/runs.py#L956)): origin allow-list,
JWT decode, blacklist (JTI), user-tokens-revoked timestamp, rate limit. The
widget endpoint trades JWT for the widget owner's `widget_key`, which is
treated as a bearer secret in its own right and gated by `is_active`.

Close codes follow a small convention:

- `1000` — clean close (run done, frontend closed)
- `1001` — server timeout (`TIMEOUT_SECONDS + 30` elapsed)
- `1011` — unhandled server error
- `4400` — bad request payload (e.g., malformed sandbox id)
- `4401` — auth failed (no retry on the client)
- `4403` — origin / ownership check failed
- `4404` — run/session/test not found for this user
- `4429` — rate limited

---

## 5. Chat message lifecycle

This is the most-used streaming path — sending a message in the chat UI.
Endpoints, timings, and the precise dispatch order:

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant FE as Vue (ChatArea.vue)
    participant API as FastAPI
    participant DB as Postgres
    participant Q as Celery + Redis broker
    participant W as Worker (_execute)
    participant R as Redis (pubsub)

    User->>FE: click "Send"
    FE->>API: POST /chat/sessions/{id}/messages
    API->>DB: INSERT user ChatMessage
    API->>DB: INSERT Run (status=PENDING)
    API->>DB: INSERT assistant ChatMessage (content="", run_id=...)
    API->>DB: COMMIT
    API->>Q: run_chat_message_task.delay(assistant_msg.id)
    API-->>FE: 201 {user_message, assistant_message, run_id}

    FE->>API: WS connect /chat/sessions/{id}/ws/{run_id}<br/>(Sec-WebSocket-Protocol: bearer.<jwt>)
    API->>R: SUBSCRIBE run:{run_id}
    API-->>FE: 101 Switching Protocols

    Q->>W: deliver task
    W->>R: PUBLISH status_change {running}
    R-->>API: forward
    API-->>FE: status_change
    loop for each step
      W->>R: PUBLISH step_start
      W->>R: PUBLISH text_delta * N
      opt tool use
        W->>R: PUBLISH tool_call
        W->>R: PUBLISH tool_result
      end
    end
    W->>DB: UPDATE Run + assistant ChatMessage<br/>(_finalize_chat_message)
    W->>DB: COMMIT
    W->>R: PUBLISH done
    R-->>API: forward + break loop
    API-->>FE: done
    API->>FE: ws.close(1000)
    FE->>API: GET /chat/sessions/{id}/messages (refetch)
    API-->>FE: assistant_message now has content
```

The corresponding code points:

- POST handler builds user_msg + Run + assistant_msg placeholder in one
  transaction and dispatches the worker —
  [chat.py:253-323](../../backend/app/api/v1/chat.py#L253-L323).
- Frontend opens the chat WS via
  [`useChatWebSocket`](../../frontend/app/composables/useWebSocket.ts#L52)
  → which wraps
  [`useWebSocketBase`](../../frontend/app/composables/useWebSocketBase.ts).
- Worker runs the engine, then writes assistant content back to the
  ChatMessage row via `_finalize_chat_message` before commit —
  [tasks.py:2641](../../backend/app/workers/tasks.py#L2641).
- On `done`, the frontend refetches the message list (TanStack Query) and
  the assistant bubble flips from streaming-buffer to canonical row.

---

## 6. The race we fixed

The original implementation looked like this:

```python
await emit("done", done_event)   # tell the browser we're finished
await _finalize_chat_message(db, chat_message_id, run)
await db.commit()                # ... and only then write the result
```

That's wrong, in a way that only shows up under realistic latency:

1. Worker emits `done` over Redis (microseconds).
2. Frontend receives `done` and refetches `/messages` (~50ms).
3. Refetch query reaches Postgres before the worker's transaction commits.
4. Refetch returns the assistant placeholder with `content=""`.
5. Frontend renders an empty bubble. F5 fixes it.

The user sees a blank message after a long wait. Maddening.

The fix flips the order — capture the done payload, finalize first, commit,
*then* emit:

```python
done_event = {"status": "success", "result": engine_result.result}
...
await _finalize_chat_message(db, chat_message_id, run)
await db.commit()
# Emit `done` AFTER commit so any WS subscriber that refetches on this
# event sees the persisted assistant message content.
await emit("done", done_event)
```

See [backend/app/workers/tasks.py:359-410](../../backend/app/workers/tasks.py#L359-L410).
The `done_event` payload is now built up inside each branch of the
try/except (success at line 373, timeout at 383, error at 395), the
finalize+commit happens unconditionally after the branches (lines 397–404),
and the emit fires last (line 410).

---

## 7. Cross-loop pitfall

Celery's prefork pool keeps worker processes alive across many tasks. Each
task's entry point looks like this:

```python
def run_agent_task(self, run_id: str) -> None:
    asyncio.run(_execute(run_id))
```

`asyncio.run()` creates a fresh event loop, runs the coroutine, and closes
the loop. The next task gets another fresh loop. That's fine for code that
only allocates loop-bound resources inside the coroutine, but breaks for
anything cached at module scope — and the SQLAlchemy async engine and
aioredis client both register protocol callbacks (`Future`s, sockets) on the
loop that created them.

Reuse a stale engine on a fresh loop and you get one of these mid-query:

```
got Future <Future pending> attached to a different loop
Event loop is closed
```

The fix is loop-bound caches. Each helper records the current loop id and
abandons the cached object when the id changes:

- `_get_session_factory()` —
  [tasks.py:68-101](../../backend/app/workers/tasks.py#L68-L101). Rebuilds
  the engine + sessionmaker on every new loop. Uses `NullPool` so we don't
  hold pooled connections across loops, and **deliberately does not call
  `dispose()`** on the old engine — the previous implementation did, and
  the dispose path itself triggered the cross-loop contamination we were
  trying to avoid. GC closes the orphan fds; PgBouncer handles real-world
  connection multiplexing.
- `_get_redis()` —
  [tasks.py:49-65](../../backend/app/workers/tasks.py#L49-L65). Same shape,
  same reasoning, but for the aioredis client.

The pattern is the same both times: compare `id(asyncio.get_running_loop())`
to the stored loop id, null out the cache on mismatch, lazily recreate.

---

## 8. WebSocket auth

Browsers cannot set custom headers on a `new WebSocket(...)` handshake, so
`Authorization: Bearer ...` is unavailable. Two real options remain:

1. **Query string** — `wss://.../ws?token=eyJ...`. Simple, but the token
   ends up in every reverse-proxy access log, every CDN edge log, and the
   `Referer` header of any image/iframe the page loads. For a JWT that grants
   API access for an hour, that's a real exposure.
2. **`Sec-WebSocket-Protocol` subprotocol** — the only "header-like"
   channel the browser exposes. Browsers send subprotocols verbatim during
   the upgrade and proxies generally don't log them.

AgentForge uses option 2 by convention: the client sends
`Sec-WebSocket-Protocol: bearer.<JWT>`, the server reads the token from
that list, and (importantly) **echoes the chosen protocol on the accept**
so the browser doesn't reject the handshake. See:

- Client:
  [`useWebSocketBase.ts:30`](../../frontend/app/composables/useWebSocketBase.ts#L30)
  — `new WebSocket(url, [\`bearer.${token}\`])`.
- Extractor:
  [`_extract_ws_token` (runs.py:940-953)](../../backend/app/api/v1/runs.py#L940-L953)
  — scans the header for any token starting with `bearer.`.
- Accept-with-protocol:
  [runs.py:993-1002](../../backend/app/api/v1/runs.py#L993-L1002) — if the
  client used a subprotocol, the server echoes it via
  `websocket.accept(subprotocol=chosen_proto)`.

The legacy `?token=` query path remains for backward compatibility (and is
still the only auth mechanism the `workflows` endpoint accepts — that one
hasn't been migrated to the shared helper). New endpoints should use the
subprotocol form.

---

## 9. Frontend reconnect

`useWebSocketBase` implements exponential backoff with a strict ceiling:

```ts
const MAX_RETRIES = 3
const BASE_DELAY = 1000
// delays: 1s, 2s, 4s
```

[useWebSocketBase.ts:45-58](../../frontend/app/composables/useWebSocketBase.ts#L45-L58)
holds the policy. The relevant rules:

- **Do not retry if `isDone`.** The run is over; reconnecting would
  subscribe to an empty channel.
- **Do not retry on close code `1000`.** Server signalled a clean close.
- **Do not retry on any code `>= 4400`.** These are policy-level rejections
  (auth, ownership, rate limit). Retrying with the same token won't help and
  may worsen rate-limit pressure. `4401` in particular ends the lifecycle —
  the user needs to re-authenticate.
- Otherwise retry up to 3 times with delays of 1s, 2s, 4s.

`connect()` re-fetches the token on every retry via `ensureToken()`, so a
refreshed access token is picked up automatically.

---

## 10. Done semantics

`isDone` is the source of truth for "the run has produced a terminal event".
It is set in exactly one place:

- `markDone()` —
  [useWebSocketBase.ts:61](../../frontend/app/composables/useWebSocketBase.ts#L61)
  — called from `useWebSocket.ts` when an incoming message has
  `event === "done"`.

It is **not** set on `ws.onclose`. That asymmetry is deliberate: the close
handler runs on every disconnect (server timeout, network blip, transient
error) and setting `isDone` there would suppress legitimate reconnects.
`isDone` is only "true" when we have evidence from the worker that the run
finished — never when we merely lost the socket.

One exception: `close()`
([useWebSocketBase.ts:66-74](../../frontend/app/composables/useWebSocketBase.ts#L66-L74))
sets `isDone = true` before closing the socket. That is correct — `close()`
is the user/component intentionally tearing down the WS (unmount, page
nav), and there is no scenario in which a reconnect after that is desired.
The nextTick-deferred `connect()` re-checks `isDone` after its
`await ensureToken()` specifically so a component that
mounts-and-immediately-unmounts doesn't leak a stray socket.

---

## 11. Operational notes

**Redis pub/sub does not buffer.** If a WebSocket subscribes to
`run:{run_id}` mid-run, every event already published is gone. For the
chat flow this is rarely visible because the frontend opens the WS
immediately after the POST returns (within a single tick), and the worker
typically takes 50-200ms to pick the task off the queue and emit its first
`status_change`. But under load — particularly with a backlogged queue —
the first one or two events can arrive before the subscriber is ready.

The mitigations are:

1. **Status check before subscribe.** Every WS endpoint loads the `Run` row
   inside its own session and inspects `run.status`. If the run is already
   in `RunStatus.TERMINAL`, the handler sends a single synthetic `done`
   event built from the persisted result/error, closes the socket, and
   never subscribes. See
   [runs.py:1078-1085](../../backend/app/api/v1/runs.py#L1078-L1085) and
   the identical pattern in
   [chat.py:510-517](../../backend/app/api/v1/chat.py#L510-L517) /
   [widgets.py:347-354](../../backend/app/api/v1/widgets.py#L347-L354).
   This handles "subscribed too late — the run already finished" without
   any client-side cleverness.
2. **Frontend refetches on `done`.** Even if some intermediate `text_delta`
   events were missed, the final assistant message is fetched from
   Postgres, so the user sees the complete answer regardless.

**Stream redis is separate from queue redis.** `REDIS_PUBSUB_URL` is
distinct from `REDIS_URL` in the settings, so a pub/sub flood can't starve
the Celery broker or the rate-limit/cache layer. Both helpers
(`_get_redis` in tasks.py, `get_pubsub_redis` on the API side) fall back to
the main `REDIS_URL` if no dedicated pubsub URL is configured.

**Timeouts.** `_ws_subscribe_and_forward` wraps the subscribe loop in
`asyncio.timeout(TIMEOUT_SECONDS + 30)`. If a worker hangs and never emits
`done`, the WS closes itself with `1001` and the frontend stops listening.
The 30-second buffer accounts for queue wait time before the worker
actually starts processing — without it, a backlogged queue would cause WS
timeouts even on healthy runs.
