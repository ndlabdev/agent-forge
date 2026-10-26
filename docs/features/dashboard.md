# Dashboard

The home page (`/dashboard`). It answers four questions, in order:

1. Does anything need me?
2. What is running now, and what runs next?
3. How did the last 7 or 30 days go?
4. What was I doing? (latest runs and agents)

The data comes from one call, `GET /dashboard/summary`
([`backend/app/core/dashboard.py`](../../backend/app/core/dashboard.py)). The
plan and the decisions behind it are in
[`docs/DASHBOARD_PLAN.md`](../DASHBOARD_PLAN.md).

---

## 1. Space: whose numbers

The app shows one space at a time: **your own**, or **one organization**
(`users.active_org_id`). The space decides only what the app shows (see
[`core/org_scope.py`](../../backend/app/core/org_scope.py)), never what a run
may use. You switch it at the top of the Dashboard, or in Settings →
Organization. The switch appears only if you belong to an organization.

Which parts follow the space:

| Part | Your own space | An organization |
|---|---|---|
| Runs: numbers, chart, recent, running now | runs you started on your personal agents | owner and admins: every run of the organization's agents; others: their own |
| Coming up | your schedules on your personal agents | owner and admins: every schedule of its agents; others: their own |
| Credits | your wallet | the organization's wallet; spending by everyone (owner and admins) or yours |
| Your agents | `/agents?space=personal` | `/agents?space={org_id}` |
| Recent activity | — | the organization's activity |
| **Needs your attention** | **everything, in every space** (each example names its organization) | same |

Runs are counted the way the Runs page and an agent's Overview count them: no
eval runs, and no runs that another run started (steps of a multi-step agent,
delegations).

## 2. Needs your attention

The panel lists only the kinds that have something in them. When none do, it
says "Nothing needs you right now."

| Kind | What | Who sees it | Goes to |
|---|---|---|---|
| `approvals` | tool calls waiting for your decision | whoever decides them (`approvals._decidable`) | `/approvals` |
| `failed_runs` | your runs that failed or timed out in the last 24 h, grouped by agent (top 3) | you | the agent's Monitoring tab, `/runs?status=error` |
| `paused_schedules` | your schedules stopped after failures or after losing access (not those of an agent in the trash) | the schedule's owner | the agent's Schedules tab |
| `kb_documents` | documents that couldn't be read, or are stuck (pending or processing for more than 35 min) | who manages the knowledge base | the knowledge base |
| `mcp_servers` | servers needing a new sign-in, or failing | who manages the server | the server |
| `alerts_fired` | your alert rules that fired in the last 24 h | you | `/alerts` |
| `webhook_callbacks` | webhook callbacks paused after failing | who manages the agent | the agent's Webhooks tab |
| `low_credits` | a wallet under your low-credit threshold (`usage_alerts.low_credit_threshold`, default 20) | yours: you; an organization's: **its owner** (the only one who can buy its credits), and only once it spends — a new organization at 0 credits isn't news | `/settings/billing` |

## 3. The numbers

The period is 7 or 30 whole UTC days, today included, for runs and credits alike. Each figure is compared with the period before, of the same length (`numbers.previous`, `credits.previous_used`).


- **Runs**: how many, and how many succeeded.
- **Failed**: errors and time-outs, shown as a share of *finished* runs. A run
  that is still going or was cancelled is not a failure.
- **Credits used**: counted by the ledger rule in
  [`core/org_usage.py`](../../backend/app/core/org_usage.py):
  - `deduction`, `usage` and `reservation` count as spent;
  - a failed run's hold, turned into a negative `refund`, does not count;
  - a positive `refund` is subtracted.
- **Credits left**, and the plan's monthly credits. The "Add credits" link
  shows only for someone who can buy credits for that wallet.
- **Runs per day**: small stacked bars beside the runs figure (`RunMiniBars`); an agent's Monitoring tab keeps the full chart (`RunOutcomeChart`).

## 4. Get started

A new account sees four steps. Each one ticks itself off from what exists:

1. make an agent;
2. run it;
3. add a knowledge base;
4. put it to work with a schedule, a webhook or a website widget.

The panel hides itself once all four are done, or when you click **Hide**.
Hiding is stored in the browser (per user), so another browser shows it again.

## 5. Freshness

- No server-side cache. The page asks again on every visit, so after you
  approve a tool call the count is already gone when you come back. The
  previous answer stays on screen while the new one loads.
- While the tab is open, the page also asks again every 30 seconds. It doesn't
  poll in the background, and it uses no live connection.
- The endpoint is small: about 30 ms on the dev data, and every query has a
  limit.

## 6. API

`GET /api/v1/dashboard/summary?period=7|30` — app sessions only (a JWT; API
keys can't call it). Any other `period` → `422 INVALID_PERIOD`.

```json
{
  "space": {"org_id": null, "name": null, "everyone": true},
  "period_days": 7,
  "attention": [{"kind": "approvals", "count": 1, "examples": []},
                {"kind": "mcp_servers", "count": 5,
                 "examples": [{"id": "…", "name": "Docs", "reason": "needs_sign_in", "space": null}]}],
  "running": {"working": 0, "waiting": 0, "runs": []},
  "upcoming": [{"id": "…", "agent_id": "…", "agent_name": "…", "task": "…", "next_run_at": "…"}],
  "numbers": {"runs": 116, "succeeded": 92, "failed": 24, "success_rate": 0.7931,
              "daily": [{"date": "2026-10-20", "succeeded": 80, "failed": 15, "other": 0}]},
  "credits": {"balance": 518, "tier": "pro", "monthly": 1200, "used": 202,
              "used_by": "everyone", "can_top_up": true},
  "recent_runs": [{"id": "…", "agent_name": "…", "task": "…", "status": "success", "source": "manual"}],
  "getting_started": {"agent": true, "run": true, "knowledge": true, "automation": true}
}
```

## 7. Files

- Backend:
  - [`app/core/dashboard.py`](../../backend/app/core/dashboard.py)
  - [`app/api/v1/dashboard.py`](../../backend/app/api/v1/dashboard.py)
  - [`app/schemas/dashboard.py`](../../backend/app/schemas/dashboard.py)
  - tests: [`tests/test_dashboard_pg.py`](../../backend/tests/test_dashboard_pg.py)
- Frontend:
  - `pages/dashboard.vue`
  - `components/dashboard/`: `Attention`, `NowNext`, `Numbers`, `RecentRuns`, `AgentsList`, `GettingStarted`, `SpaceSwitch`, `RecentActivity`
  - `components/run/OutcomeChart.vue`
  - `queries/useDashboard.ts`
