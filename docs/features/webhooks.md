# Webhooks

An agent's webhook does two things:
- a **trigger URL** that starts a run when something posts JSON to it;
- a **callback** that posts each run's end to a URL of yours.

Plan and history: [`WEBHOOKS_PLAN.md`](../WEBHOOKS_PLAN.md) · test cases run on the main account: [`webhooks-test-cases.md`](webhooks-test-cases.md). Pro and Business plans.

Code:
- `core/webhooks.py`: tokens, templates, which runs, payload, signing, delivery queue;
- `api/v1/webhooks.py`: management and the trigger;
- `core/agent_access.py`: who may run an agent unattended.

## 1. One webhook per agent and person

`agent_webhooks` holds one row per (agent, person). On an organization's agent each member has their own, and **receives callbacks for their own runs only**.

- Opening the tab creates nothing. **Enable** (`POST …/webhooks/enable`) makes the webhook and its trigger URL.
- The top switch (`is_active`) turns the whole webhook off: the URL starts nothing and no callbacks are sent. The settings are kept.
- Leaving an organization, or being removed from it, turns your webhooks on its agents off (`agent_access.stop_for_org_exit`).

An organization's owner sees each member's webhook on its agents (`GET …/webhooks/members`: whose, on or off, triggers, and the callback's host only) and can turn one off (`POST …/webhooks/{id}/disable`). The member is told, and only the member can turn it back on, because it runs as them. Enabling or saving a webhook goes by the plan its runs use: the organization's plan for its agents.

## 2. The trigger URL

`POST /api/v1/webhooks/{token}/trigger`, with no sign-in. The token is the secret.

- **The token is kept only as its SHA-256.** The URL is shown once, when the webhook is first enabled or when it is regenerated. After that only its last 4 characters are shown. Regenerating stops the old URL at once.
- **Who:** the run belongs to the webhook's owner (`origin = "webhook"`). It runs only while they may still use the agent (`can_use_agent`: their own personal agent, or an organization's agent they are still a member of). It goes through every check a run of theirs has (`_preflight_and_create_run`): the plan and credits of the pool the run pays from, and the plan's concurrent-run limit. A Free plan is refused. Any refusal about who or what is a 404, so a token reveals nothing.
- **Body:** any JSON up to 64 KB.
  - Without a task template, the body must carry `"task"`.
  - With a template, `{{payload}}` is replaced by all of the JSON (cut at 8,000 characters), and `{{payload.a.0.b}}` by one value. A missing value is empty. This is plain replacement: nothing is evaluated or expanded twice.
  - Errors: bad JSON → 400, too large → 413, nothing to run → 422 `NO_TASK`.
- **`Idempotency-Key`:** the same key within 24 hours returns the same run (200, `"replayed": true`). The key's SHA-256 is kept in `webhook_trigger_keys` (`INSERT … ON CONFLICT DO NOTHING` on (webhook, key)), first without a run, then with it. Requests with the same key at once make one run; the others get 409 or the run. A key whose request died is taken over after 2 minutes; a refused run (credits, plan…) frees it. The sweep drops keys after a day.
- **Answers go back to the caller only if the owner allows it** (`return_result`, off by default). While it is off, whoever holds the URL learns only that a run started: `id`, `status`, `created_at`. The answer goes to the owner's callback, and `?wait` is refused (403 `ANSWERS_NOT_RETURNED`).
- **`?wait=N`** (at most 30, needs `return_result`): waits up to N seconds for the run to end. Returns 200 with the answer if it ends in time, otherwise 202 with the run. The database connection goes back to the pool between looks.
- **Limit:** 10 requests a minute per URL.

## 3. Callbacks

When a run ends, `_finish_run` (`_send_webhook_callback`) **queues** a delivery. Conditions:
- only for a top-level run (not a step's run or a delegated run);
- not for an eval's runs;
- only if the run's status is in the webhook's `events`;
- only if its source is in the webhook's `sources`: `api`, `chat`, `schedule`, `batch`, `webhook`, `widget`, `mcp`, `a2a`. By default every source except `chat` is on.

### Delivery (`webhook_deliveries` is the queue)

```
pending → sending → done
                  ↘ retrying (next_attempt_at) → sending → … → failed
```

- `deliver_webhook` (notifications queue) claims a delivery with one atomic `UPDATE`, so only one worker ever sends it. It holds no database transaction while it POSTs.
- Retries happen on 5xx, 408, 429, timeouts and network errors: after 1 min, 5 min, 30 min, 2 h and 6 h (6 attempts in all). Any other 4xx is final.
- `sweep_webhook_deliveries` runs every 2 minutes. It re-enqueues deliveries a lost task left behind (stuck in `sending`, or due and never picked up) and drops finished deliveries older than 30 days.
- After 20 deliveries in a row fail for good, the callback **pauses** (`callback_paused_reason`) and sends one notice. Saving the webhook turns it back on.
- **Send again** (`POST …/deliveries/{id}/resend`) makes a new delivery of the same run's end.

### The request

The request goes to the IP that passed the SSRF check. SNI and certificate verification use the real hostname (`tools/_ssrf.resolve_pinned`). Redirects are never followed. The URL must be HTTPS, and a private or unresolvable one is refused when saved (422).

| Header | |
| --- | --- |
| `X-AgentForge-Delivery` | the delivery id, the same on every retry; use it to skip duplicates |
| `X-AgentForge-Signature` | `t=<unix>,v1=<hex HMAC-SHA256(secret, "<t>." + raw body)>`; reject a `t` more than 5 minutes off |
| `X-Webhook-Signature` | `hex HMAC-SHA256(secret, raw body)`, for older receivers |

The body (`version: 2`, a superset of version 1):

```json
{"version": 2, "event": "run.success", "agent_id": "…", "agent_name": "…", "run_id": "…",
 "run_url": "https://…/runs/…", "user_id": "…", "source": "schedule", "task": "…",
 "status": "success", "result": "… (≤ 20,000 characters)", "result_truncated": false,
 "error": null, "duration_ms": 1234, "credits_used": 1, "timestamp": "…",
 "output": {…}, "steps": {…}, "batch_id": "…", "schedule_id": "…"}
```

`output`, `steps`, `batch_id` and `schedule_id` are present only when they apply. The tab shows how to verify a request in Python and Node.js; both samples are checked against real signatures.

## 4. API

| Method | Path | |
| --- | --- | --- |
| GET | `/agents/{id}/webhooks` | the webhook, or `null` |
| POST | `/agents/{id}/webhooks/enable` | make or turn on (the URL only the first time) |
| PUT | `/agents/{id}/webhooks` | `callback_url`, `callback_secret`, `events`, `sources`, `task_template`, `is_active` |
| POST | `/agents/{id}/webhooks/regenerate` | a new URL, shown once |
| POST | `/agents/{id}/webhooks/test` | sends the version 2 shape, the same way a real delivery goes |
| GET | `/agents/{id}/webhooks/deliveries` | the log (state, attempts, next attempt, source) |
| POST | `/agents/{id}/webhooks/deliveries/{did}/resend` | send again |
| POST | `/webhooks/{token}/trigger` | start a run (`?wait=`, `Idempotency-Key`) |

Webhooks on platform API keys were removed: they could be registered but were never sent. The agent's callback is the only outbound path.
