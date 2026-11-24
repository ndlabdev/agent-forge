# Batch runs

Run one agent over many tasks: a list (one task per line), or a table — a
template filled in from each row. Agent page → **Use → Batch**. Pro and
Business plans.

Plan, decisions and what each phase measured: [`BATCH_RUN_PLAN.md`](../BATCH_RUN_PLAN.md).

## How a batch runs

Nothing watches a batch. Its tasks (`batch_run_items`) are the queue of
record, and three short pieces of code move it
([`workers/batch_runner.py`](../../backend/app/workers/batch_runner.py)):

| Piece | When | What |
| --- | --- | --- |
| `advance(batch)` | task `advance_batch` (queue `maintenance`): after creation, after every run of the batch ends, from the sweep | Under a lock on the batch's row, claims as many pending tasks as may run now (`FOR UPDATE SKIP LOCKED`), makes each an ordinary `Run` (`runs.batch_id`), enqueues `run_agent`. Closes the batch when nothing is pending or running. |
| `on_run_ended(run)` | `tasks._execute`, after any run | For a run of a batch: records the task's outcome and the batch's counters in one transaction — once, however often it is called — and asks for the next `advance`. |
| `sweep()` | beat, every 60 s (`sweep_batches`) | Records tasks whose run ended without the call above, fails tasks whose run is gone, advances batches nobody is advancing. |

How many tasks run at once = the batch's `concurrency` (default 3), capped by
the plan (Pro 5, Business 10), within the owner's plan limit of concurrent
runs (a batch slows down for runs started by hand, not the other way round).
At most that many runs of a batch are in the `agent_runs` queue at a time —
never the whole batch.

A task's run has the id `uuid5(item, attempt)`: handing a task out twice
can't make two runs or charge twice.

## States

| Batch | Meaning |
| --- | --- |
| `pending` → `running` | Tasks are being handed out. |
| `completed` | Every task ran (succeeded, failed or timed out). One notification. |
| `cancelled` | The owner cancelled: pending tasks are `cancelled` and never run; running ones finish and are counted; `completed_at` is set when the last ends. |
| `stopped` | It ended early and keeps its pending tasks. `stop_reason`: `insufficient_credits`, `agent_unavailable`, `account_inactive` — a failure the next task would hit too. **Resume** continues it. |

Task: `pending`, `running`, `success`, `error`, `timeout`, `cancelled`.

## Money

- Estimate and the check before starting use one function
  ([`core/run_cost.py`](../../backend/app/core/run_cost.py)): the agent's
  model price per task — for an agent with steps, the sum of its steps and
  parallel branches. A provider the owner has a key for costs 0.
- Each run reserves and pays for itself, as any run does.
- Out of credits mid-way → `stopped`, not a failure per remaining task.
- **Retry failed** runs the `error` / `timeout` tasks again as new runs
  (`attempt + 1`), charged like any other. The earlier runs stay in the history.

## A batch from a table

The browser reads the CSV (papaparse; 2 MB) and sends
`{template, columns, rows}`; the server never reads a file.
[`core/batch_table.py`](../../backend/app/core/batch_table.py) fills
`{{column}}` in **one pass** — a cell that contains `{{another column}}`
stays text — and refuses the whole request, naming the row, if one row can't
be used.

Limits: 2,000 rows · 30 columns · column names of letters, digits, spaces and
underscores (any script), up to 64 characters · 5,000 characters per cell ·
10,000 per task.

## Results

- `GET /batch-runs/{id}` — the batch and its counters (small; polled while it changes).
- `GET /batch-runs/{id}/items` — tasks a page at a time, by state; each result a 300-character preview. The run's page has all of it.
- `GET /batch-runs/{id}/export?format=csv|json` — streamed. CSV: the table's
  columns (or `task`), `status`, `result`, `output.<field>` for each
  top-level field of the agent's output schema, `error`; UTF-8 with a BOM.
- `DELETE /batch-runs/{id}` — the batch, its tasks and rows; its runs stay.

## Security

| Risk | What is done |
| --- | --- |
| Reading or steering someone else's batch | Every endpoint filters by owner and answers 404 otherwise (tested per endpoint with a second user). |
| CSV / formula injection — results are written by a model, rows may come from anyone | A cell starting with `=`, `+`, `-`, `@`, tab or CR is written with a leading `'`. |
| A cell smuggling a placeholder | One-pass fill; values are never read as placeholders. |
| Prompt injection through rows, multiplied by the batch | Not preventable in general. An agent whose tools act outside the app asks for confirmation before a batch; an agent that needs a person's approval (tool approval or an approval step) is refused a batch — nobody is there to approve; the agent's guardrails apply to each run. |
| Flooding the runs queue | Limits on rows, concurrency (per plan), two open batches per account, rate limits (create 5/min; resume and retry 10/min), and never more than `concurrency` runs of a batch queued. |
| Parsing hostile files on the server | No file reaches the server. |
| Logs | Ids and counts only — never a row, a task or a result. |

## Operations

- Metrics: `batch_items_total{status}`, `batches_ended_total{outcome}`,
  `batch_sweep_repairs_total` (should stay near zero: each count is a run
  that ended without telling its batch).
- A run that was in flight when its worker was **hard-killed** is only
  reclaimed by the stuck-run reaper, about 65 minutes later (true of every
  run, not only a batch's). Its task holds one of the batch's slots until
  then, is then recorded as `timeout`, and the batch closes. The other tasks
  go on meanwhile.
- No state lives in a worker's memory or in Redis: a deploy, a lost task or a
  Redis outage only delays a batch until the next sweep.

## Tests

`tests/test_batch_pg.py` (real Postgres: handing out, concurrency, counting
once, plan limit, cancel, stop, sweep, resume, retry, table, paging, export,
delete, access), `tests/test_batch_table.py` (template, limits, CSV cells).
