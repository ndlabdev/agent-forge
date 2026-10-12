# Multi-step agents

An agent can have **steps**. Instead of answering with its own prompt, model
and tools, it runs other agents one step after another: each step gives one
agent a task, and may use the results of the steps before it.

There is one concept — the agent — and one kind of run. (Until 2026-10-12
this was a separate feature, "workflows", with its own tables, API and pages.
Workflows and their runs were converted into agents and runs by migration
`w7n8o9w0f1l2`; plan and history: [`WORKFLOW_AS_AGENT_PLAN.md`](../WORKFLOW_AS_AGENT_PLAN.md).)

---

## 1. Data

| Where | What |
| --- | --- |
| `agents.pipeline` (JSONB, NULL for an ordinary agent) | The steps. An agent either has steps or a prompt of its own; which one is fixed when it is created. |
| `runs.mode = 'pipeline'` | A run of a multi-step agent. |
| `runs.pipeline` | `{steps, current_step, total_steps, credits, cost}` — the run's own copy of the steps (editing the agent doesn't change a run in progress), where it is, and what its steps cost so far. |
| child runs | Each agent a step runs is an ordinary `Run` with `parent_run_id` / `root_run_id` = the multi-step run, `depth = 1`, and `pipeline_step` = the step's number. |
| `approval_requests` | An approval step is a request of the run with `tool_name = 'pipeline_approval'` and `tool_input = {message, agent_name}`. |
| LangGraph checkpoint tables | State after every step, on a separate psycopg pool (`STEP_CHECKPOINT_POOL_SIZE`). Thread id = run id. Pruned 7 days after the run ends. |

The multi-step run itself costs **0 credits**: the steps' runs are charged as
they run, and the totals are kept in `runs.pipeline`.

## 2. Steps

Schema: [`schemas/pipeline.py`](../../backend/app/schemas/pipeline.py). Up to 20 steps.

| `step_type` | Fields | What it does |
| --- | --- | --- |
| `agent` | `agent_id`, `task_template`, `on_error` (`stop`/`skip`), optional `research: {depth}` | Runs one agent. With `research`, the step is a Deep Research run and its result is the report. |
| `parallel` | `branches[]` (2–5 × `agent_id` + `task_template`), `on_error` | Runs its agents at the same time. |
| `condition` | `condition: {source, operator, value, then_step, else_step}` | Chooses the next step. Can't be the last step. |
| `approval` | `approval: {message_template, timeout_seconds, on_reject_step}` | Pauses until a person decides. Rejected → `on_reject_step`, or the run stops. Unanswered → the run stops (it never loops back on its own). |

Templates: `{{input}}` is the task given to the agent; `{{step_N.result}}` is
the result of step N.

**Which agents a step may name:** the same owner (or organization), active,
and single-step. A multi-step agent can't be a step. An agent that is a step
of another agent can't be deleted (`409 AGENT_IS_A_STEP`).

## 3. Running

`POST /agents/{id}/run`, chat, schedules, webhooks, batch, the widget, MCP and
A2A all start a multi-step agent the same way as any other agent
(`_execute_inner` in [`workers/tasks.py`](../../backend/app/workers/tasks.py)
hands the run to [`workers/pipeline_runner.py`](../../backend/app/workers/pipeline_runner.py)).

- The steps are a LangGraph state graph, one node per step
  ([`core/pipeline_graph.py`](../../backend/app/core/pipeline_graph.py)).
- **A worker dies mid-run:** the run stays `running`; a sweeper
  (`resume_stale_pipeline_runs`) continues it from the last finished step.
  Steps that finished don't run again; a step's run that was cut off is
  refunded and retried (child run ids are deterministic, so nothing is
  charged twice).
- **One executor at a time:** a Redis lease (`lock:pipeline_run:<id>`) with a heartbeat.
- **Limits:** one step runs at most 5 times per run (a condition or a
  rejected approval sending the run back — every repeat of an agent step is
  paid for), 50 step executions per run in all, 35 minutes of running time
  (time spent waiting for an approval doesn't count).
- **Long results:** a step's result is kept whole, but only its first 24,000
  characters go into a later step's task or an approval message (with a note
  saying how much was left out) — a later step pays for every character it is
  given.
- **Approval:** the run goes to `waiting_approval`; deciding in the run page,
  the chat, `/approvals` or the notification resumes it.
- **Finishing:** the same code as any run (`_finish_run`): notifications,
  webhooks, chat message, trace export.

## 4. What applies to a multi-step agent, and what doesn't

It has no prompt, model, tools, knowledge or memory of its own — its steps'
agents do. So Playground, Knowledge, Memory, Examples, A/B tests and
Auto-Optimize (which all act on one agent's own prompt and run) are refused
with `400 NOT_FOR_MULTI_STEP_AGENT`, as are file attachments and Deep Research
on the run itself. Chat history is not passed to the steps: every message is a
new run of the steps.

What does apply:

- **Versions** — editing the steps saves a version (`agent_versions.pipeline`).
  Restoring one checks that the agents its steps name are still usable. A
  version saved before steps were versioned restores the rest and leaves the
  steps as they are.
- **Export / import** — the file carries the step agents under made-up keys
  (`step_agents`), and the steps name those keys; nothing in it names an agent
  of the account it came from. Import creates the step agents and the agent
  in one transaction. Refused (`409 STEP_AGENT_UNAVAILABLE`) while a step
  names an agent that is gone.
- **Marketplace / clone** — a multi-step agent can be public. Cloning it gives
  the cloner a private copy of each step agent, with the clone's steps naming
  those copies: **publishing shares the step agents' prompts and settings**,
  which the step editor says next to the switch. `409 CLONE_UNAVAILABLE` while
  one of its steps needs fixing.
- **Evals** — each case is an ordinary run of the steps (a parent run with its
  steps' runs under it), scored on the final answer. Cases can't be Deep
  Research or use the source / faithfulness checks
  (`400 EVAL_CASE_NOT_FOR_MULTI_STEP`), and an agent with an approval step
  can't be evaluated (`400 EVAL_HAS_APPROVAL_STEP`). The estimate is the sum of
  its steps' prices per case. Eval runs don't count in the agent's
  statistics, notify, or call webhooks.
- **Being a collaborator** of another agent — unless it has an approval step.

The shared code for moving an agent with its step agents is
[`core/agent_bundle.py`](../../backend/app/core/agent_bundle.py).

## 5. API and UI

- `pipeline` on `POST /agents`, `PUT /agents/{id}` and in agent responses
  (steps carry `agent_name` when read).
- `GET /runs/{id}` of a multi-step run adds `pipeline_view` (steps with agent
  names, current step, totals) and `child_runs` (the steps' runs, with a
  preview of each result). A step's run carries `pipeline_step`.
- Run events on the run's WebSocket: `pipeline_progress` as steps start and finish.
- UI: *New Agent → Agent with steps* (step editor,
  `components/agent/StepsForm.vue`); the agent page has a **Steps** tab; the
  run page shows the steps live (`components/run/PipelineSteps.vue`). Runs
  converted from old workflow runs whose step runs never recorded their step
  are listed under the steps instead of inside them.

## 6. Tracing

A multi-step run and the runs of its steps (and whatever those delegate to)
share one trace, as any parent/child runs do. LangGraph's own LangSmith
reporting is forced off when the graph module is imported — traces go out
only through the app's OTLP export.

## 7. Tests

`tests/test_pipeline_exec_pg.py` (running, crash recovery, approvals, credits),
`tests/test_pipeline_api_pg.py` (API rules, versions, export/import, clone, eval suites), `tests/test_pipeline_schema.py`,
`tests/test_pipeline_graph.py`, `tests/test_run_finish_pg.py`.
