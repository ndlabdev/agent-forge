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
| `runs.pipeline` | `{steps, current_step, total_steps, credits, cost, skipped}` — the run's own copy of the steps (editing the agent doesn't change a run in progress), where it is, and what its steps cost so far. |
| child runs | Each agent a step runs is an ordinary `Run` with `parent_run_id` / `root_run_id` = the multi-step run, `depth = 1`, and `pipeline_step` = the step's number. |
| `approval_requests` | An approval step is a request of the run with `tool_name = 'pipeline_approval'` and `tool_input = {message, agent_name}`. |
| LangGraph checkpoint tables | State after every step, on a separate psycopg pool (`STEP_CHECKPOINT_POOL_SIZE`). Thread id = run id. Pruned 7 days after the run ends. |

The multi-step run itself costs **0 credits**: the steps' runs are charged as
they run, and the totals are kept in `runs.pipeline`.

## 2. Steps

Schema: [`schemas/pipeline.py`](../../backend/app/schemas/pipeline.py). Up to 20 steps.
How steps name each other: [`core/pipeline_refs.py`](../../backend/app/core/pipeline_refs.py).
Why it looks like this: [`STEPS_SIMPLIFY_PLAN.md`](../STEPS_SIMPLIFY_PLAN.md).

Every step has an `id` (given by the server, fixed for the life of the step),
an optional `name`, and a `step_number` the server assigns from its place in
the list.

| `step_type` | In the editor | Fields | What it does |
| --- | --- | --- | --- |
| `agent` | Run an agent | `agent_id`, `task_template`, `on_error` (`stop`/`continue`), optional `research: {depth}` | Runs one agent. With `research`, the step is a Deep Research run and its result is the report. |
| `parallel` | Run agents at the same time | `branches[]` (2–5 × `agent_id` + `task_template`), `on_error` | Runs its agents at the same time. The result is their answers, each under its agent's name; an agent that failed is left out (with `continue`). |
| `approval` | Ask me to approve | `approval: {message_template?, timeout_seconds, on_reject?}` | Pauses until a person decides. Without a question, the person is shown the result above. Rejected → the step named by `on_reject` is redone with the reviewer's note, or the run stops. Unanswered → one reminder at half time, then the run stops (it never goes back on its own). Can't be the first step. |

There is no condition step. Any step after the first may carry
**`when: {source, operator, value}`** — "Only run this step when…". When it
doesn't hold, the step is skipped (no run, no credits, reported as
`skipped`) and the run goes on with the step below.

- `source`: a step above — its result, one agent of a parallel step, a field
  of a structured answer (`output_schema` of the step's agent), or an
  approval's decision.
- `operator`: `is`, `is_not` (case, surrounding quotes and closing
  punctuation don't count), `contains`, `not_contains` (whole words:
  "approved" is not in "disapproved"), `has_result`, `no_result`. No regex.

**References** in a task, a question or a `when`:

| Written | Means |
| --- | --- |
| `{{input}}` | What the agent was asked |
| `{{previous}}` | The latest result above this step |
| `{{step:<id>.result}}` | The result of a step |
| `{{step:<id>.<n>.result}}` | The n-th agent of a parallel step |
| `{{step:<id>.output.<field>}}` | A field of a step's structured answer |

Steps are stored by id, so moving or removing a step never changes what
another step means. People and the API may still write a step by its number
(`{{step_2.result}}`); it becomes the id when the steps are saved, and the
editor shows ids as numbers again. A reference to a later step, or to one
that doesn't exist, is refused (422). A value is filled in once: braces
inside a result are text.

A step that is **redone** after a rejection is given its earlier answer
(first 8,000 characters) and the reviewer's note (up to 1,000) after its
task. A note is kept only with a rejection.

**Which agents a step may name:** one that belongs with this agent
(`core/agent_access.step_space`: an organization's agent, any agent of its
organization — whoever made it — that whoever sets the steps may use; a
personal agent, its owner's own), active,
single-step, and not set to ask for approval before using its tools
(`400 STEP_AGENT_NEEDS_APPROVAL` — as a step it has nobody to ask; turning
that on for an agent that is already a step is refused the same way). A
multi-step agent can't be a step. An agent that is a step of another agent
can't be deleted (`409 AGENT_IS_A_STEP`).

Steps saved before 2026-10-13 were converted by migration `wc3s4t5e6p7s`
(ids added, references rewritten, `skip` → `continue`).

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
- **Limits:** one step runs at most 5 times per run (a rejected approval
  sending the run back — every repeat of an agent step is paid for), 50 step
  executions per run in all, 35 minutes of running time (time spent waiting
  for an approval doesn't count).
- **Long results:** a step's result is kept whole, but only its first 24,000
  characters go into a later step's task or an approval message (with a note
  saying how much was left out) — a later step pays for every character it is
  given.
- **Approval:** the run goes to `waiting_approval`; deciding in the run page,
  the chat, `/approvals` or the notification resumes it. A waiting run does
  **not** count toward the account's concurrent runs (`RunStatus.COUNTED`) —
  instead at most 10 runs of one agent may wait at once
  (`MAX_WAITING_PER_AGENT`; the next one ends with `TOO_MANY_WAITING`). The
  reminder at half time is sent by the existing beat task that expires
  paused runs (`approval_requests.reminded_at` makes it once).
- **Finishing:** the same code as any run (`_finish_run`): notifications,
  webhooks, chat message, trace export.

## 4. What applies to a multi-step agent, and what doesn't

It has no prompt, model, tools, knowledge or memory of its own — its steps'
agents do. So Knowledge, Memory, Examples and
Auto-Optimize (which all act on one agent's own prompt and run) are refused
with `400 NOT_FOR_MULTI_STEP_AGENT`, as are file attachments and Deep Research
on the run itself. Chat history is not passed to the steps: every message is a
new run of the steps.

What does apply:

- **Versions** — editing the steps saves a version (`agent_versions.pipeline`); how versions work in general: [`AGENTS.md`](AGENTS.md) §5.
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
- `POST /agents/steps/estimate` — credits one run of the given steps would
  use, before they are saved (every step counted once; a Deep Research step
  at its multiple). The editor shows it under the steps.
- `GET /runs/{id}` of a multi-step run adds `pipeline_view` (steps with agent
  names, current step, totals) and `child_runs` (the steps' runs, with a
  preview of each result). A step's run carries `pipeline_step`.
- Run events on the run's WebSocket: `pipeline_progress` as steps start and finish.
- UI: *New Agent → Agent with steps* — start from a recipe
  (`utils/stepRecipes.ts`) or one empty step. The editor is
  `components/agent/StepsForm.vue` with `components/agent/steps/*`; each
  step is a card that says in a sentence what it does, references are
  inserted from a menu and shown as step numbers
  (`utils/pipelineRefs.ts`), and what stops a save is written on the step.
  The agent page has a **Steps** tab; the
  run page shows the steps live (`components/run/PipelineSteps.vue`). Runs
  converted from old workflow runs whose step runs never recorded their step
  are listed under the steps instead of inside them.

## 6. Tracing

A multi-step run and the runs of its steps (and whatever those delegate to)
share one trace, as any parent/child runs do. LangGraph's own LangSmith
reporting is forced off when the graph module is imported — traces go out
only through the app's OTLP export.

## 7. Tests

`tests/test_pipeline_refs.py` (references and conditions), `tests/test_pipeline_exec_pg.py` (running, crash recovery, approvals, credits),
`tests/test_pipeline_api_pg.py` (API rules, versions, export/import, clone, eval suites), `tests/test_pipeline_schema.py`,
`tests/test_pipeline_graph.py`, `tests/test_run_finish_pg.py`.
Browser and API cases run on a real account: [`multi-step-steps-test-cases.md`](multi-step-steps-test-cases.md).
