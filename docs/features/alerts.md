# Alerts

AgentForge ships **two independent alerting subsystems**. They share a name
and a settings nav-section, but they monitor different things, are triggered
by different code paths, and have different data models. This doc treats
them as two features that happen to live next to each other.

## 1. Purpose — two distinct features

### 1a. Usage alerts (personal, billing-shaped)

**Who:** every user, including Free. **What:** thresholds on the user's
*overall consumption* — credit balance and monthly spend. There is
exactly **one** `usage_alerts` row per user (unique constraint on
`user_id` in `backend/app/models/usage_alert.py:14`). **When fired:** at
*run-dispatch time*, not on a timer — `_preflight_and_create_run` calls
`_check_usage_alerts` (`backend/app/workers/tasks.py:314`) on every
attempted run. **Why:** to nudge the user about their own wallet before
they get billed or blocked on the next run.

### 1b. Alert rules (power-user / team observability)

**Who:** Pro and Business tiers only — Free is rejected with `HTTP 403`
(`backend/app/api/v1/alert_rules.py:68`). **What:** declarative watchers
on *agent telemetry* — error rate, latency, cost, run volume — scoped to
a single agent or to "all my agents". **When fired:** by a Celery beat
job (`evaluate_alert_rules`) that polls **every 120 seconds**
(`backend/app/workers/celery_app.py:65`). **Why:** so operators can be
paged when a production agent regresses.

## 2. Usage alerts data model

`UsageAlert` (`backend/app/models/usage_alert.py:10`) holds *settings*,
not events.

| Field | Type | Default | Purpose |
| --- | --- | --- | --- |
| `id` | `String` (UUID) | generated | PK. |
| `user_id` | FK `users.id` | — | Unique — at most one row per user. |
| `low_credit_enabled` | `Boolean` | `true` | Fire when balance drops to/below `low_credit_threshold`. |
| `low_credit_threshold` | `Integer` | `20` | Credit balance trigger (credits, not USD). |
| `monthly_budget_enabled` | `Boolean` | `false` | Toggle for monthly budget tracking. |
| `monthly_budget_limit` | `Integer` | `0` | Monthly cap in credits. `0` = unlimited. When reached, *new runs are blocked* by `_preflight_and_create_run`. |
| `alert_in_app` | `Boolean` | `true` | Create a `Notification` row. |
| `alert_email` | `Boolean` | `false` | Also send transactional email via `send_email`. |
| `last_low_credit_alert_at` | `TIMESTAMP` | `NULL` | Cooldown marker. |
| `last_budget_alert_at` | `TIMESTAMP` | `NULL` | Cooldown marker shared between 80 % and 100 % budget alerts. |
| `created_at` / `updated_at` | `TIMESTAMP` | `now()` | Audit. |

The shared cooldown is **24 hours** (`_ALERT_COOLDOWN`,
`backend/app/workers/tasks.py:531`). `last_budget_alert_at` is shared by
the 80 % warning and 100 % "reached" alerts, so once one fires the other
is suppressed for the rest of the day.

## 3. Alert rules data model

`AlertRule` (`backend/app/models/alert_rule.py:31`) is the recipe;
`AlertEvent` is the log line produced when the recipe matches.

| Field | Type | Default | Purpose |
| --- | --- | --- | --- |
| `id` | `String` (UUID) | generated | PK. |
| `user_id` | FK `users.id` | — | Owner; cascade-deletes. |
| `agent_id` | FK `agents.id` (nullable) | `NULL` | `NULL` = watch all of the user's agents in aggregate; otherwise scoped to that agent. |
| `name` | `String(200)` | — | Human label (2–200 chars). |
| `metric` | `String(30)` | — | One of `error_rate`, `consecutive_failures`, `cost_per_day`, `avg_duration`, `run_count` (`AlertMetric`, `backend/app/models/alert_rule.py:10`). |
| `operator` | `String(5)` | — | `gt`/`gte`/`lt`/`lte` (`AlertOperator`, `backend/app/models/alert_rule.py:21`). |
| `threshold` | `Float` | — | Comparison value; units depend on metric (see §5). |
| `window_minutes` | `Integer` | `60` | Metric look-back (5–1440). |
| `cooldown_minutes` | `Integer` | `60` | Minimum delay between fires of the same rule (5–1440). |
| `channel_in_app` | `Boolean` | `true` | Drop a `Notification` row. |
| `channel_email` | `Boolean` | `false` | Send email via Resend. |
| `is_active` | `Boolean` | `true` | Pause without deleting. |
| `last_triggered_at` | `TIMESTAMP` | `NULL` | Cooldown anchor. |
| `created_at` / `updated_at` | `TIMESTAMP` | `now()` | Audit. |

**Per-user cap:** 20 rules (`_MAX_RULES_PER_USER`,
`backend/app/api/v1/alert_rules.py:26`). Creation is rate-limited to
**10/hour** via key `rl:alert_rule_create:{user_id}`.

> **Operators and channels.** The spec mentions `==` and a `webhook`
> channel — the implementation supports neither (see §13).

## 4. AlertEvent — the fired-event log

`AlertEvent` (`backend/app/models/alert_rule.py:67`) is an append-only
audit row written whenever a rule fires.

| Field | Type | Purpose |
| --- | --- | --- |
| `id` | UUID | PK. |
| `rule_id` | FK `alert_rules.id` | Rule that fired. Cascade. |
| `user_id` | FK `users.id` | Denormalised owner — backs the events index without joining rules. |
| `agent_id` | FK `agents.id` (nullable, `SET NULL`) | Snapshot at fire time; survives agent deletion. |
| `metric` / `operator` / `threshold` | snapshot copies | Freeze what actually fired even if the rule is edited later. |
| `metric_value` | `Float` | The observed value that crossed `threshold`. |
| `message` | `Text` | Pre-rendered human string built by `_build_alert_message` (`backend/app/workers/tasks.py:1783`). |
| `created_at` | `TIMESTAMP` | Fire time; also the cursor key for `/events`. |

There is **no `acknowledged_at`** in the schema — events are write-once
and read-many. Acknowledgement is handled implicitly through the
`notifications` table, which has its own read/dismiss state. The compound
index `idx_alert_events_user_created_id` on `(user_id, created_at, id)`
backs cursor pagination on `/events`.

## 5. Evaluation flow (alert rules)

`evaluate_alert_rules_task` (`backend/app/workers/tasks.py:1544`) is the
Celery beat task at a **120 s** cadence. Work happens in
`_evaluate_alert_rules`:

1. **Acquire Redis lock** `lock:evaluate_alert_rules` (`nx=True, ex=300`).
   If another worker holds it, exit cleanly — safe with multiple beat
   instances.
2. **Fetch active rules** in one query joining `User` (must be active) and
   optionally `Agent` (for display name).
3. **Per rule:** cooldown gate (`last_triggered_at + cooldown_minutes`
   in future → skip) → `_compute_metric` over `now − window_minutes`
   (`None` = no data = no breach) → `_check_threshold` → on breach,
   insert `AlertEvent`, set `last_triggered_at = now`, queue
   side-effects.
4. **Side-effects:** `channel_in_app` → add `Notification`
   (`event="alert_triggered"`); `channel_email` + user email → queue
   HTML email.
5. **Commit once** for all rules, then `asyncio.gather` over queued
   emails so a slow Resend call doesn't block the transaction.
6. **Release lock** in `finally` so the next tick can run on schedule.

### Metric semantics

| Metric | Units | Computation |
| --- | --- | --- |
| `error_rate` | percent (0–100) | `errors / total * 100` over terminal runs in window. Returns `None` when `total == 0`. |
| `consecutive_failures` | count | Walks the last 20 terminal runs newest-first, counts the leading streak of `ERROR`/`TIMEOUT`. |
| `cost_per_day` | USD | `SUM(total_cost)` over the last **24 h** (ignores `window_minutes`). |
| `avg_duration` | milliseconds | `AVG(duration_ms)` over terminal runs in window. |
| `run_count` | count | Total runs (any status) in window. |

Scope follows `agent_id`: if set, the SQL filter is `Run.agent_id == rule.agent_id`; otherwise it's `Run.user_id == rule.user_id` (i.e. all the user's agents).

## 6. Usage alert flow (run-dispatch hook)

Usage alerts don't run on a timer — they fire only when the user is
actively starting a run. `_check_usage_alerts`
(`backend/app/workers/tasks.py:534`) is called from
`_preflight_and_create_run` after balance/quota checks and evaluates:

- **Low credit:** `user.credits <= low_credit_threshold` and 24 h cooldown
  up → fire `low_credits`.
- **Monthly budget 100 %:** `monthly >= monthly_budget_limit` → fire
  `budget_exceeded`. The dispatcher will also block the run.
- **Monthly budget 80 %:** `monthly >= 0.8 * monthly_budget_limit` →
  fire `budget_warning` (shares cooldown with the 100 % alert).

Side-effects route through `_send_usage_notification`: a `Notification`
row when `alert_in_app=True`, plus an email when `alert_email=True` *and*
`user.email_notifications` is on.

## 7. Action: email

Both subsystems send through `send_email` (Resend). Templates differ:

- **Alert rules:** HTML card with red "Alert Triggered" header, rule
  name, pre-rendered `message`, CTA to `${FRONTEND_URL}/alerts`. Subject
  `AgentForge Alert: {rule.name}`. All values pass through `html_escape`.
- **Usage alerts:** smaller `<h2>` + `<p>` body, CTA to
  `${FRONTEND_URL}/settings/usage-alerts`. Subject equals the `title`
  (e.g. `Low credit balance: 12 credits remaining`).

Emails are best-effort — failures log but never raise. For alert rules,
emails dispatch *after* the DB commit via `asyncio.gather(...,
return_exceptions=True)` so one slow recipient never blocks others.

## 8. Action: webhook

**Not implemented.** Channels are limited to `channel_in_app` and
`channel_email` (booleans on `alert_rules`). Adding webhook delivery
would require new columns (`webhook_url`, `webhook_secret`, retry
policy) plus a POST step in `_evaluate_alert_rules` shipping a JSON
envelope like `{rule_id, event_id, metric, value, threshold, fired_at,
agent_id}`. Until that lands, the only programmatic integration is
**polling `/alerts/events`** with the cursor parameter.

## 9. Evaluation cycle (mermaid)

```mermaid
flowchart TD
    A[Celery beat tick<br/>every 120 s] --> B{Acquire Redis lock<br/>lock:evaluate_alert_rules}
    B -->|held by other worker| Z[Exit cleanly]
    B -->|acquired| C[SELECT active rules<br/>JOIN users + agents]
    C --> D{For each rule}
    D --> E{Cooldown still active?}
    E -->|yes| D
    E -->|no| F[_compute_metric<br/>over window_minutes]
    F -->|None - no data| D
    F --> G{_check_threshold<br/>value OP threshold?}
    G -->|false| D
    G -->|true| H[INSERT AlertEvent<br/>UPDATE last_triggered_at]
    H --> I{channel_in_app?}
    I -->|yes| J[INSERT Notification]
    I -->|no| K{channel_email?}
    J --> K
    K -->|yes| L[Queue email]
    K -->|no| D
    L --> D
    D -->|all rules done| M[COMMIT once]
    M --> N[asyncio.gather<br/>send queued emails]
    N --> O[Release Redis lock]
```

## 10. API endpoints

All routes are under `/api/v1/`. Auth via `get_current_user` is required
on every endpoint.

### Alert rules — `/alerts`

| Method | Path | Purpose | Notes |
| --- | --- | --- | --- |
| `GET` | `/alerts/rules` | List the user's rules (max 50) with joined `agent_name`. | `?agent_id=` — only the rules on that agent (its Alerts tab). |
| `POST` | `/alerts/rules` | Create a rule. | Pro/Business only; 10/hour rate-limited; 20-rule cap. |
| `GET` | `/alerts/rules/{id}` | Fetch one rule. | 404 if not owned by caller. |
| `PATCH` | `/alerts/rules/{id}` | Partial update. | All `AlertRuleUpdate` fields are optional. |
| `DELETE` | `/alerts/rules/{id}` | Delete a rule. | `204 No Content`. Cascades to events. |
| `GET` | `/alerts/events` | Paginated event history. | Cursor pagination via `cursor`+`limit` (1–50, default 20); `meta.total` returns the full count. `?agent_id=` — only alerts about that agent. |
| `GET` | `/alerts/stats` | Aggregate stats. | See §11. |

An agent's **Alerts** tab lists the rules on that agent (on / off, last
fired), its latest alerts, and **New rule for this agent**, which opens
`/alerts/new?agent={id}` with the agent filled in and comes back to the tab.

### Usage alerts — `/usage-alerts`

| Method | Path | Purpose | Notes |
| --- | --- | --- | --- |
| `GET` | `/usage-alerts` | Read the caller's settings + current `monthly_spending`. | Returns defaults if no row exists yet. |
| `PUT` | `/usage-alerts` | Upsert settings. | Creates the row on first call. |

## 11. Stats endpoint

`GET /alerts/stats` returns
`{total_rules, active_rules, events_24h}` for the dashboard header. The
handler runs two scalar queries — one over `alert_rules` (with a
`CASE WHEN is_active` aggregate) and one over `alert_events` filtered to
the last 24 h. There is **no per-agent breakdown** in the payload —
clients that want "agents affected" should derive it from `/events`.

## 12. Common usage examples

**Agent error rate > 10 % over 30 minutes:**

```json
POST /api/v1/alerts/rules
{
  "agent_id": "agt_abc",
  "name": "Support bot error spike",
  "metric": "error_rate", "operator": "gt", "threshold": 10,
  "window_minutes": 30, "cooldown_minutes": 60,
  "channel_in_app": true, "channel_email": true
}
```

**Daily cost spike > $5 on an agent:** same shape, with
`metric: "cost_per_day"`, `operator: "gt"`, `threshold: 5.0`.
`cost_per_day` always uses a fixed 24 h window — `window_minutes` is
ignored by the metric query.

**Three consecutive failures, any agent:** same shape, with
`agent_id: null`, `metric: "consecutive_failures"`, `operator: "gte"`,
`threshold: 3`.

**Usage alert at low-credit and 80 % of monthly budget:**

```json
PUT /api/v1/usage-alerts
{
  "low_credit_enabled": true, "low_credit_threshold": 50,
  "monthly_budget_enabled": true, "monthly_budget_limit": 10000,
  "alert_in_app": true, "alert_email": true
}
```

The 80 % warning fires automatically once `monthly_spending >= 8000`;
the 100 % alert fires at `>= 10000` and the dispatcher then blocks new
runs.

## 13. Limitations

- **No webhook channel.** Only in-app + email; JSON-payload delivery and
  Slack/Discord templates are not implemented (§8).
- **No nested or boolean conditions.** A rule fires on exactly one
  metric vs. one threshold — no "error_rate > 10 % AND run_count > 50".
- **No `==` operator.** Only `gt/gte/lt/lte`.
- **No maintenance windows.** Rules keep evaluating during planned
  downtime; workaround is `PATCH` `is_active=false` or bump
  `cooldown_minutes`.
- **120 s minimum reaction time.** Alerts are at best ~2 minutes behind
  reality (one beat tick) and longer if the lock is held or the queue is
  backed up.
- **24 h shared cooldown on usage alerts**, with `last_budget_alert_at`
  shared by the 80 % and 100 % budget thresholds.
- **Single `usage_alerts` row per user** — organisations cannot configure
  org-wide usage alerts independently of members'.
- **`cost_per_day` window is fixed at 24 h** — `window_minutes` is
  ignored for that metric.
- **Free tier locked out of alert rules.** Existing rules for users
  downgraded to Free continue to evaluate until explicitly deleted.
