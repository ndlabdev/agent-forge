# Developers (the API page)

`/developers` is how you call Heedpilot from your own code: guides to get
started, then a reference of every endpoint an API key may call, each with its
scopes and code that runs as is. The plan and the decisions behind it are in
[`docs/DEVELOPERS_PLAN.md`](../DEVELOPERS_PLAN.md).

API keys come with Pro and Business. On Free, the page shows the plans instead.

## One source: the API's own spec

The reference is not written by hand. `GET /api/v1/developer/openapi.json`
(signed in) builds an OpenAPI document from the running app
(`api/v1/developer_docs.py`):

- **Which routes:** every route under `/api/v1` whose dependencies take an API
  key with a scope (`require_scope`). Admin routes are left out. The webhook
  trigger (`POST /webhooks/trigger/{token}`) is in it too, with
  `x-auth: trigger-url`: its URL's token is the secret, not a key.
- **What each says:** `x-scopes` (the scopes the key needs), its parameters,
  body and responses, and the schemas they use.
- It is built once per process (routes change only with a restart).

The page reads that document (`utils/openapi.ts`). It makes:

- the groups of the reference;
- the fields of each endpoint;
- an example response;
- code in cURL, Python and JavaScript.

So the page can't promise an endpoint the API doesn't have. "Download the
OpenAPI spec" saves the same document, to generate a client.

A test checks that every route a key may call is in the spec, with its scopes,
and nothing that isn't (`tests/test_run_cancel_pg.py`).

## The page

- **Left:** search (title, method, path, scope, group), the guides, the
  reference by group with counts. On a phone, all of it sits behind one button.
- **Guides:**
  - **Run an agent from your code:** a key, then `?wait=60`, then what to do
    when it takes longer.
  - **Keys, scopes and errors:** the scopes with how many endpoints each
    opens, the errors, and what stays sign-in only.
  - **Test an agent in CI:** a GitHub Actions job that runs an eval suite.
  - **Webhooks:** the trigger URL, and checking a callback's signature.
  - **MCP & A2A:** `claude mcp add`, the A2A card.
- **An endpoint:** what it does, its scopes, its parameters and body, how it
  fails. Beside it is the code. A path with `{agent_id}` has an agent picker
  that fills in one of your own agents.
- The URL keeps the place (`?guide=…`, `?op=post-runs-run-id-cancel`).
- The base URL is the API's (`runtimeConfig.public.apiBase`), not the page's
  origin. The page's cURL, run with a real key, returns 200 (E2E).

## Scopes

17 scopes. These three are new:

| Scope | Opens |
|---|---|
| `approvals:read` | `GET /approvals`, `/approvals/count`, `/approvals/{id}` |
| `approvals:write` | `POST /approvals/{id}/decide` |
| `usage:read` | `GET /analytics/report`, `GET /billing/transactions` (with `meta.balance`) |

Other endpoints now take a key:

- **Batch runs:** `runs:read` to read them, `runs:create` to make, stop,
  resume, retry or delete one.
- **A run's trace:** `GET /runs/{id}/trace`, with `runs:read`.

A key reaches only its space, and, if it is limited to some agents, only
those agents:

- **Batches and approvals:** only those of the key's agents.
- **`/analytics/report`:** a key limited to some agents must name one as
  `agent_id`, or it gets 403 `KEY_LIMITED_TO_AGENTS`.
- **`/billing/transactions`:** these are your own credits, so a key of an
  organization gets 403 `PERSONAL_ONLY`.

**Secrets stay sign-in only.** No key reads or sets a secret's value.

## Stopping a run

`POST /runs/{id}/cancel` (`runs:create`), and **Stop** on the run's page in the
app.

| The run is | What happens | Answer | Credits |
|---|---|---|---|
| pending | stopped at once | 200 `cancelled` | none were taken |
| waiting for approval | stopped at once; its approval request expires | 200 `cancelled` | its reservation is given back |
| working | stops after the step it is on | 202 `stopping` | charged as a finished run, once it has called the model |
| a step of a multi-step run | — | 409 `RUN_IS_A_STEP` | stop the run it belongs to |
| ended | — | 409 `RUN_FINISHED` | — |

How a working run stops (`core/run_cancel.py`):

- The API sets a flag in Redis for an hour.
- The flag is checked:
  - by the engine before each step (its own flag, or its parent's);
  - by Deep Research as each phase begins;
  - by a multi-step run before each step and after its graph.
- A step under way finishes first. Nothing is cut off half-way through a tool
  call or a write.
- Stopped before its first model call, it costs nothing. After that, it is
  charged as a finished run would be: what it streamed was work done.

### Edge cases

- **Stopped while the worker sets it up.** The worker marks a run as running
  only if it is still pending or running, so a run stopped in that moment
  never starts. Its reservation is rolled back with it. The same holds for a
  multi-step run.
- **Batches.** A stopped task's run counts as `cancelled` in its batch, not as
  failed.
- **Callbacks.** A webhook callback may ask for the `cancelled` event.
- **A2A and MCP.** A2A shows a stopped run as `canceled`, MCP as `cancelled`.

**Not yet:**

- A step's run waiting inline for a tool approval stops only once that
  approval is decided or expires.
- A2A `tasks/cancel` still answers "can't be cancelled".

## Waiting for the answer

`POST /agents/{id}/run?wait=N` (N up to 120 seconds) waits for the run to
end:

| What happened | Answer |
|---|---|
| it ended in time | 200, with its result |
| it is still working, or it waits for an approval | 202, with the run |
| `wait=0` (the default) | 201, at once, as before |

The connection goes back to the pool between looks (once a second).

## Tests

- **`tests/test_run_cancel_pg.py`:**
  - stopping a run: pending, waiting, working;
  - which runs you may stop: only your own, not a step's;
  - a stop racing the worker's start, for an ordinary run and a multi-step one;
  - charging: before and after the run worked;
  - a multi-step run stopped mid-way;
  - `wait`;
  - the spec;
  - batches, approvals and usage over a key.
- Mutations of each guard were caught.
- E2E on the demo account:
  - the Developers page: search, the reference, a key made in Settings, the
    page's cURL run with it, the spec downloaded, the key revoked;
  - Stop on a pending run, with the workers paused: the badge reads
    "Stopped", and the queued task skips the run.
