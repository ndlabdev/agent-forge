# Analytics (Insights › Analytics)

A period of your runs: how many there were, how many failed and why, what
they cost, how long they took, and where they came from. Every number opens
the runs behind it on the Runs page. The plan and the decisions behind it are
in [`docs/ANALYTICS_PLAN.md`](../ANALYTICS_PLAN.md).

## What is counted

The same as the Dashboard and the Runs page
([`core/dashboard.py`](../../backend/app/core/dashboard.py)):

- **Runs:** an agent's own runs. Eval runs are counted apart ("+N eval runs").
  Runs made by another run (a step of a multi-step agent, a delegation) are
  not counted.
- **Space:** the one selected in the app. In your own space, these are runs
  you started on your personal agents. In an organization, its owner and
  admins see everyone's runs; anyone else sees their own.
- **Period:** 7, 30 or 90 whole UTC days ending today, or a custom range of
  days (both ends included, at most 366). Each figure is compared with the
  period of the same length just before.
- **Failed:** errors and time-outs. A cancelled run is not a failure. The rate
  is a share of **finished** runs, and a day with none has no rate (not 0%).
- **Credits:** taken from the ledger, using the rule in
  [`core/org_usage.py`](../../backend/app/core/org_usage.py):
  - it covers runs, evals, images and optimizations;
  - a failed run's returned hold is not spending;
  - with an agent or source filter, only those runs' charges count.

  "AI providers charged $…" is the providers' price, which matters with your
  own keys. You pay in credits.
- **Time:** the time a run *worked*, which is its duration less any wait for a
  person to approve a tool call (as the Runs page shows it). It is given as a
  median, with the 95th percentile.
- **Why it failed:** a short list of reasons
  ([`core/run_reasons.py`](../../backend/app/core/run_reasons.py)). The same
  rules run in SQL (counting, the Runs filter) and in Python:

  | Reason | From |
  |---|---|
  | Ran out of time | a time-out, or "time limit", "timed out" |
  | AI provider quota used up | "quota" |
  | AI provider busy | "overloaded", "rate limit", "429", … |
  | Model rejected the request | "rejected the request", … |
  | Out of credits | "insufficient credits", … |
  | Hit its step limit | "max steps", … |
  | Tools unavailable | "unknown tool", … |
  | Other | anything else |

## The page

- **Space:** the switch at the top (Personal or an organization, as on the
  Dashboard) changes the space for the whole app and clears the agent filter,
  which belonged to the other space.
- **Filters:** period (7 / 30 / 90 days, Custom…), agent and source. They live
  in the URL.
- **Four figures:**
  - runs, with the number that succeeded;
  - failed, as a share of finished runs, with "see them";
  - credits spent;
  - typical time.
- **Per day:** one chart with tabs for Runs (succeeded / failed / other),
  Credits, Failure rate and Time. Clicking a day opens that day's runs.
- **Four tables:** by agent (top 5 and how many in all), why runs failed,
  where runs came from, and by model ("No model answered" means it failed
  before a model replied). Every row opens its runs.
- **Export:** Summary, By agent, or Every run, all as CSV with the same
  numbers. Formulas are defused.

## Down to the runs

Each link opens `/runs` with the page's range (`from`, `to`), agent, source and
the row's own filter:

| Link | Filter it adds |
|---|---|
| A reason | `status=failed&reason=…` |
| "see them" | `status=failed` |
| A day | `from` and `to` set to that day |
| A model | `model` |
| A source | `source` |
| An agent | `agent` |

The Runs page shows these as chips you can clear, plus "Back to Analytics".
A test checks that each count on Analytics equals the number of runs the
Runs list returns for its link.

## API

- `GET /api/v1/analytics/report?period=7|30|90 | start&end, agent_id?, source?`
  - app sessions only;
  - returns `kpis`, `daily`, `by_agent`, `by_source`, `by_model` and `by_reason`;
  - an invalid range or source returns `422`.
- `GET /api/v1/analytics/export?report=summary|cost_by_agent|runs` (with
  `period` or `start_date` and `end_date`, plus `agent_id` and `source`):
  the same numbers, up to 10,000 runs.
- `GET /api/v1/runs`:
  - `reason=…`;
  - `status=failed` (error or time-out);
  - `date_from` and `date_to` as `YYYY-MM-DD` take whole UTC days.
- The older `/analytics/overview`, `/error-trends`, `/cost-trends`,
  `/model-comparison` and `/scheduled-vs-manual` remain for API users. Error
  trends now use the same reasons and no longer count cancelled runs.

## Files

- Backend:
  - `core/analytics.py`
  - `core/run_reasons.py`
  - `api/v1/analytics.py`
  - `api/v1/runs.py`
  - tests: `tests/test_analytics_report_pg.py`
- Frontend:
  - `pages/analytics.vue`
  - `components/analytics/`: `Kpis`, `Trend`, `Breakdown`
  - `components/chart/DailyBars.vue`
  - `queries/useAnalytics.ts`
  - `utils/runs.ts` (`RUN_REASON`)
  - `pages/runs/index.vue` (the filter chips)
