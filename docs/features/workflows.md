# Workflows — Multi-Step Agent Pipelines

A **workflow** chains multiple agents (and optional branching gates) into a
single executable pipeline. Step *N* runs an agent against a task template that
can interpolate the result of any earlier step, so a research agent's output
becomes a summarizer's input becomes a writer's input — all triggered by one
`POST /workflows/{id}/run` call.

Workflows are built on top of the same `_execute_inner` engine that powers
single-shot runs ([`workers/tasks.py:136`](../../backend/app/workers/tasks.py));
the orchestrator at
[`_execute_workflow_body`](../../backend/app/workers/tasks.py) just sequences
child runs and threads their outputs through a template resolver.

---

## 1. Purpose

A workflow answers: *"Given one user input, how do I run a sequence of agents
where each step can react to the previous step's output?"* Typical shapes:

- **Pipeline** — `research → summarize → write` (each step feeds the next).
- **Fan-through with branching** — `classify → (condition) → reply_path_A | reply_path_B`.
- **Stage-gated review** — `draft → critique → revise`, stopping early if
  critique reports issues.

Each step is itself a real `Run` row, so workflow steps inherit everything
single-shot runs already do: tools, memory, BYOK, credits, transcripts, audit.
The orchestrator only owns ordering, templating, and rollup.

---

## 2. Data model

Two tables, both JSONB-heavy.

### `workflows` ([`models/workflow.py`](../../backend/app/models/workflow.py))

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `String` PK | UUID |
| `user_id` | `String` FK → `users.id` (CASCADE) | Owner |
| `name` | `String(200)` | Required |
| `description` | `Text` | Optional |
| `steps` | `JSONB` | Ordered list of step definitions (see §3) |
| `is_active` | `Boolean` | Soft-delete flag |
| `total_runs` | `Integer` | Counter, bumped atomically on each run |
| `created_at` / `updated_at` | `timestamptz` | |

GIN index `idx_workflows_steps_gin` on `steps` (`jsonb_path_ops`) lets us
query workflows by which agent they reference.

### `workflow_runs` ([`models/workflow_run.py`](../../backend/app/models/workflow_run.py))

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `String` PK | UUID |
| `workflow_id` | FK → `workflows.id` | |
| `user_id` | FK → `users.id` | Denormalized for ownership checks |
| `input` | `Text` | User-supplied trigger input |
| `status` | `String(20)` | `pending` / `running` / `success` / `error` / `timeout` |
| `current_step` | `Integer` | Last `step_number` the orchestrator was on |
| `total_steps` | `Integer` | `len(workflow.steps)` at start |
| `result` | `Text` | Final step's text on success |
| `error_message` | `Text` | On failure |
| `total_credits_used` | `Integer` | Sum across child runs |
| `total_cost` | `Numeric(10,6)` | Sum across child runs |
| `duration_ms` | `Integer` | Wall-clock total |
| `started_at` / `completed_at` / `created_at` | `timestamptz` | |

Child runs link back via `Run.workflow_run_id`
([`models/run.py:60`](../../backend/app/models/run.py)); the detail endpoint
joins on this so the UI can render each step's full transcript.

> **Note on step results storage** — the orchestrator carries `step_results`
> in process memory (`dict[int, str]`) for the lifetime of the worker task; it
> is **not** persisted as a separate `step_results` JSONB map on
> `workflow_runs`. The replay-able trace lives in the child `Run` rows.

---

## 3. Step definition

Validated by `WorkflowStepDef` in
[`schemas/workflow.py:34`](../../backend/app/schemas/workflow.py). Two
`step_type` variants share the array:

### Agent step

```json
{
  "step_number": 1,
  "step_type": "agent",
  "agent_id": "agt_…",
  "task_template": "Research recent papers on {{input}}",
  "on_error": "stop"
}
```

| Field | Notes |
| --- | --- |
| `step_number` | 1-indexed integer, unique within the workflow, used as the branch target. |
| `agent_id` | Must reference an active agent owned by the caller (re-checked at create, update, **and** run). |
| `task_template` | Up to 10 000 chars. Supports `{{input}}` (the workflow's trigger input) and `{{step_N.result}}` (the text result of an earlier step). |
| `on_error` | `"stop"` (default) terminates the workflow on a failed child run; `"skip"` records an empty result and advances to the next step. |

### Condition step

```json
{
  "step_number": 2,
  "step_type": "condition",
  "condition": {
    "source": "{{step_1.result}}",
    "operator": "contains",
    "value": "URGENT",
    "then_step": 3,
    "else_step": 5
  }
}
```

Operators (`schemas/workflow.py:7`): `contains`, `not_contains`, `equals`,
`not_equals`, `regex_match`, `is_empty`, `is_not_empty`. `regex_match` is
length-capped (pattern ≤ 500 chars, source truncated to 10 000 chars) to
contain ReDoS. The last step in a workflow **cannot** be a condition — it
must produce a terminal result.

> The brief suggests a `depends_on` DAG and `condition: "step_X.status ==
> 'success'"` style guards. The current implementation is a **linear list
> with explicit branching nodes** rather than a freeform DAG. Ordering is by
> `step_number`; branching is opt-in via condition steps that jump the
> execution pointer. Pure DAG dependencies (`depends_on`) are roadmap.

---

## 4. Execution model

`run_workflow_task` ([`workers/tasks.py:810`](../../backend/app/workers/tasks.py))
is the Celery entry point; the body lives in `_execute_workflow_body`
([`workers/tasks.py:908`](../../backend/app/workers/tasks.py)). The loop walks
`steps` using an integer `pointer`, maintaining `step_results: dict[int, str]`
in memory.

For each iteration:

1. **Idempotency guard** — if the `WorkflowRun` is already in
   `RunStatus.TERMINAL`, re-publish `done` and exit. Protects against Celery
   retries replaying a completed workflow (CRIT-REL-2 in
   `PRODUCTION_AUDIT.md`).
2. **Resolve placeholders** — `_resolve_template` does a single-pass regex
   replace of `{{input}}` and `{{step_N.result}}`. Replacement is one-shot so
   a step's output cannot inject further placeholders into a downstream
   template.
3. **Branch (condition steps)** — evaluate `source` (after templating) with
   `operator`/`value`, jump `pointer` to `then_step` or `else_step` via the
   `step_lookup` map. Emit `step_done` with `status: "condition"`.
4. **Run (agent steps)** — create a child `Run` row with `status=PENDING` and
   `workflow_run_id` set, then call `_execute_inner` **inline** (same Celery
   task, no extra hop). Once the child reaches a terminal state, refresh and
   record `result` into `step_results[step_number]`.
5. **Handle failure** — on `child_run.status != SUCCESS`:
   - `on_error == "stop"` → flush totals, mark workflow `ERROR`, publish
     `done`, return.
   - `on_error == "skip"` → store `""` and advance.
6. **Advance** — `pointer += 1` (or jump for condition).
7. **Update progress** — `current_step` and rollups committed every step;
   `step_start` / `step_done` events published to Redis.

### Safety limits

- `MAX_EXECUTIONS = 50` — hard cap on iterations to defeat condition loops.
  Hitting it marks the run `ERROR` with `"possible infinite loop"`.
- The top-level `_execute_workflow_inner` wraps everything in try/except so
  any uncaught exception still moves the row to `ERROR` and publishes `done`
  on a fresh DB session (CRIT-REL-1) — without this, a worker crash would
  leave the row `RUNNING` forever and the UI would never settle.

### Final state

The orchestrator records the **last executed step's** result as
`workflow_run.result` (not the last step in the array — important when
condition branches skip the tail).

---

## 5. Streaming

`/api/v1/workflow-runs/{workflow_run_id}/ws`
([`workflows.py:398`](../../backend/app/api/v1/workflows.py)) is a JWT-auth'd
WebSocket. Auth happens **before** `accept()` (resource-exhaustion guard),
including JTI blacklist and user-token revocation checks.

The handler subscribes to Redis pub/sub channel
`workflow_run:{workflow_run_id}` and forwards messages to the client until
it sees `event: "done"` or the 600 s timeout fires. If the row is already
terminal at connect time, the handler sends `done` immediately and closes.

Events published by the orchestrator (`_publish` in
[`workers/tasks.py`](../../backend/app/workers/tasks.py)):

| Event | Payload | When |
| --- | --- | --- |
| `status_change` | `{status: "running"}` | After workflow flips to `RUNNING`. |
| `step_start` | `{step, agent_id, task}` (task truncated to 200 chars) | Before each agent step's child run is dispatched. |
| `step_done` | `{step, status, result}` (result truncated to 500 chars) | After each agent step **or** condition evaluation. Condition steps use `status: "condition"`. |
| `done` | `{status, result}` (result truncated to 1000 chars) | Terminal state — `success`, `error`, or `timeout`. Triggers the WS to close. |

The frontend [`workflows/runs/[id].vue`](../../frontend/app/pages/workflows/runs/[id].vue)
mounts `<WorkflowLiveStream>` while `status ∈ {pending, running}`, then
falls back to the static child-run list once `done` arrives.

> The brief mentioned `step_started`, `step_completed`, `step_failed`,
> `workflow_completed`. The implementation collapses these into the four
> events above — failure is encoded in `step_done.status`, and workflow
> completion is the single `done` event.

---

## 6. Cost accounting

Pre-flight at run-start ([`workflows.py:211`](../../backend/app/api/v1/workflows.py)):

1. Collect every agent step's `agent.model_preference`, resolve to a provider
   via `get_provider` (default `anthropic` for `auto`/empty).
2. Look up which of those providers have an active BYOK key for the user.
3. Count `non_byok_steps` (steps whose provider is **not** BYOK-covered).
4. Compute `min_cost = get_credit_cost("claude-haiku-4-5-20251001") * non_byok_steps`
   as a floor estimate. If `user.credits < min_cost`, return HTTP 402
   `INSUFFICIENT_CREDITS`.

Also at pre-flight: `active_runs + len(agent_ids)` must fit within the
tier's `get_concurrent_limit` — workflow steps each occupy a concurrency
slot. Returns HTTP 429 with `CONCURRENT_LIMIT_EXCEEDED` otherwise.

Actual debits happen **per child run** via the standard run-engine path
(`_reserve_credits` → `_release_credits`/`_finalize_credits` in
[`workers/tasks.py`](../../backend/app/workers/tasks.py)). The workflow
totals are a rollup: `total_credits += child_run.credits_used` after each
child terminates. Two consequences:

- **Conditional skips are free.** A condition step that jumps over later
  agent steps never creates child runs for them, so they consume zero
  credits — the pre-flight `min_cost` was only a floor and any "headroom"
  stays in the user's balance.
- **Failed steps still cost** whatever the engine spent before the error
  (token budget consumed pre-failure). Refunds from the child engine's
  partial-failure path bubble up automatically.

---

## 7. Status lifecycle

```mermaid
stateDiagram-v2
    [*] --> pending : POST /workflows/{id}/run
    pending --> running : worker picks up task
    running --> success : last executed step OK
    running --> error : step failure with on_error=stop \n / MAX_EXECUTIONS hit \n / uncaught exception
    running --> timeout : child run wall-clock exceeded
    success --> [*]
    error --> [*]
    timeout --> [*]
```

The `CHECK` constraint
`ck_workflow_runs_status_valid` ([`workflow_run.py:21`](../../backend/app/models/workflow_run.py))
enforces the allowed set: `pending | running | success | error | timeout`.
There is no `cancelled` state — kill-switch / pause-resume are roadmap (§10).

---

## 8. Execution diagram

A three-step workflow with a condition branch:

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant API as POST /workflows/{id}/run
    participant Q as Celery (run_workflow_task)
    participant Eng as _execute_inner
    participant DB as Postgres
    participant Bus as Redis pub/sub
    participant WS as /workflow-runs/{run_id}/ws

    User->>API: input = "deploy plan for service X"
    API->>API: pre-flight (BYOK coverage, min_cost, concurrency)
    API->>DB: INSERT workflow_runs (status=pending)
    API->>Q: run_workflow_task.delay(workflow_run_id)
    API-->>User: 201 { id }

    User->>WS: connect (JWT)
    Q->>DB: UPDATE workflow_runs SET status=running, started_at
    Q->>Bus: status_change {status: running}
    Bus-->>WS: status_change

    Note over Q: Step 1 (agent: researcher)
    Q->>Bus: step_start {step:1, agent_id, task}
    Bus-->>WS: step_start
    Q->>DB: INSERT runs (workflow_run_id, status=pending)
    Q->>Eng: _execute_inner(child_run.id)
    Eng->>DB: child run → SUCCESS, result="…paper list…"
    Q->>Bus: step_done {step:1, status:success, result:"…"}
    Bus-->>WS: step_done

    Note over Q: Step 2 (condition: contains "URGENT")
    Q->>Q: _resolve_template + _evaluate_condition
    Q->>Bus: step_done {step:2, status:condition, result:"matched → Step 3"}
    Bus-->>WS: step_done

    Note over Q: Step 3 (agent: writer, task uses {{step_1.result}})
    Q->>Bus: step_start {step:3, ...}
    Q->>Eng: _execute_inner(child_run.id)
    Eng->>DB: child run → SUCCESS
    Q->>Bus: step_done {step:3, status:success, ...}

    Q->>DB: UPDATE workflow_runs SET status=success, result, totals
    Q->>Bus: done {status:success, result:"…"}
    Bus-->>WS: done
    WS-->>User: close
```

---

## 9. Validation

At create/update ([`workflows.py:89`](../../backend/app/api/v1/workflows.py)
and `WorkflowCreate` / `_validate_steps` in
[`schemas/workflow.py`](../../backend/app/schemas/workflow.py)):

- **Length** — 1 ≤ steps ≤ 20; `name` ≤ 200; `task_template` ≤ 10 000;
  `condition.source` / `value` ≤ 1 000.
- **Agent ownership** — every `agent_id` in agent steps is verified to be an
  active agent owned by the user.
- **Branch targets** — `then_step` and `else_step` must reference an
  existing `step_number` in the same workflow.
- **Terminal-shape** — the last step cannot be a condition (it would have no
  result to record).
- **Per-step shape** — agent steps require `agent_id` + `task_template`;
  condition steps require a `condition` object (enforced by Pydantic
  `model_validator`).

Validation **also re-runs at `POST /workflows/{id}/run`** — agents that have
been deleted or deactivated since the workflow was saved produce HTTP 400
`INVALID_AGENTS`, so a stale definition can't silently fail mid-execution.

Template placeholders are **not** statically type-checked: a
`{{step_7.result}}` that references a non-existent step number simply
resolves to an empty string at runtime. Cycle detection is implicit via the
`MAX_EXECUTIONS = 50` guard rather than a static graph walk; this catches
both branch loops and operator misconfigurations.

---

## 10. Pause / resume

**Not currently supported.** There is no `PAUSED` status, no
`POST /workflow-runs/{id}/cancel` endpoint, and the orchestrator runs the
entire workflow inside a single Celery task (no checkpoints between steps
beyond the in-DB `current_step` counter).

Roadmap items in this space:

- Cooperative cancel via Redis flag polled between steps (mirrors per-run
  cancel).
- True pause/resume by persisting `step_results` to
  `WorkflowRun.step_results JSONB` and breaking each step into its own
  Celery task, so a paused workflow can be re-driven by a later enqueue.
- `depends_on`-style explicit DAG with parallel-fan-out execution.

---

## 11. API endpoints

Mounted under `/api/v1`
([`api/v1/__init__.py:35`](../../backend/app/api/v1/__init__.py)).

| Method | Path | Scope | Purpose |
| --- | --- | --- | --- |
| `GET` | `/workflows` | `workflows:read` | List workflows (cursor-paginated, agent names enriched). |
| `POST` | `/workflows` | `workflows:write` | Create a workflow; validates agent ownership and step refs. |
| `GET` | `/workflows/{id}` | `workflows:read` | Fetch one workflow with agent-name enrichment. |
| `PUT` | `/workflows/{id}` | `workflows:write` | Update name/description/steps/`is_active`. |
| `DELETE` | `/workflows/{id}` | `workflows:write` | Soft-delete (sets `is_active=false`). |
| `POST` | `/workflows/{id}/run` | `workflows:run` | Start a workflow run (rate-limited via `run_rate_limit`). |
| `GET` | `/workflows/{id}/runs` | `workflows:read` | List runs for a workflow (cursor-paginated). |
| `GET` | `/workflow-runs/{run_id}` | `workflows:read` | Run detail with child-run list. |
| `WS`   | `/workflow-runs/{run_id}/ws?token=…` | (JWT) | Live event stream. |

All write/run mutations gate on `require_scope`; the WebSocket validates a
JWT (including JTI blacklist and user-token revocation) before
`accept()`-ing.

---

## 12. Common pitfalls

- **Circular branching.** A condition step whose `then_step` jumps back to
  an earlier step is legal — and unbounded only by `MAX_EXECUTIONS = 50`.
  Treat that cap as a failure, not a feature; design conditions to always
  make forward progress.
- **Step output too large for the next step's context.** Child runs cap
  their own output and the orchestrator passes the full `result` string
  through `_resolve_template` into the next agent's task. If step 1 returns
  20 KB of research notes and step 2 is a small-context model, the engine
  will truncate or fail at token-budget time. Mitigations: insert a
  "summarize" agent step, or use BYOK with a longer-context model for the
  consumer.
- **Schema mismatch in template references.** Placeholders are stringly
  typed. `{{step_2.result}}` when step 2 is a condition step (no `result`)
  resolves to `""`; `{{step_7.result}}` when there are only 5 steps also
  resolves to `""`. Validate visually in the workflow editor — there is no
  static error at create time.
- **Stale agent references.** Deleting / deactivating an agent that is
  referenced by a workflow does not delete the workflow; the next
  `POST /workflows/{id}/run` returns HTTP 400 `INVALID_AGENTS`. Either
  re-activate the agent or update the workflow.
- **`on_error: skip` masks failures.** Using `skip` on a step whose result
  is fed into a downstream `{{step_N.result}}` placeholder means the
  downstream agent sees an empty string and may produce confidently-wrong
  output. Prefer `stop` unless the downstream agent is explicitly designed
  to handle missing input.
- **Concurrency math.** A 5-step workflow costs **5 concurrent-run slots**
  at pre-flight, not 1 — the API rejects with HTTP 429 if the user's tier
  cap would be breached. Larger workflows on the free tier can fail to
  start even when total credit balance is fine.
- **`min_cost` is a floor, not a quote.** Pre-flight uses
  Haiku pricing × non-BYOK step count. The actual debit depends on each
  child run's model selection (which can escalate to Sonnet via the router
  based on task content), so a workflow that passed pre-flight can still
  return `BUDGET_EXCEEDED` on a single expensive step. Plan headroom
  accordingly.

## Executor có checkpoint và step chờ duyệt (LangGraph)

> Thiết kế, lý do và kết quả kiểm chứng: [`LANGCHAIN_STACK_PLAN.md`](../LANGCHAIN_STACK_PLAN.md).

- `WORKFLOW_ENGINE=legacy | langgraph` (mặc định `legacy`) chọn executor cho workflow run **mới**; run giữ engine nó bắt đầu (`workflow_runs.engine`).
- `langgraph`: mỗi step là một node (`core/workflow_graph.py`), state lưu vào Postgres sau từng step (`core/checkpointer.py`). Worker chết giữa chừng → `resume_stale_workflow_runs` (beat 60 giây) chạy tiếp đúng step; step đã xong không chạy lại và không trừ credit lại (`workers/workflow_runner.py`).
- Step `approval` (chỉ `langgraph`): workflow chuyển sang `waiting_approval`, không giữ worker hay credit. Duyệt → step kế; từ chối hoặc hết hạn → `on_reject_step` nếu có, không thì workflow dừng với lỗi. Yêu cầu duyệt nằm trong `approval_requests` (`workflow_run_id`), hiện ở hộp duyệt chung và trên trang workflow run.
- Trace: mọi run của một workflow run nằm trong một trace, dưới span `workflow <name>`.

