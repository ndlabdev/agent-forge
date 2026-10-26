# Activity (Insights › Activity)

What changed in the space selected in the app, day by day: who made, changed
or removed an agent, a knowledge base, a tool, a connection, a schedule or a
key. Each day also says how many runs there were, and that number opens those
runs. The plan and the decisions behind it are in
[`docs/ACTIVITY_PLAN.md`](../ACTIVITY_PLAN.md).

## Who sees what

The page follows the space selected in the app, as the Dashboard and
Analytics do:

- **Your own space:** the changes you made there. Nobody else sees them.
- **An organization:** the changes its members made in it.
  - Its owner and admins see all of them.
  - Anyone else sees all but **Keys & access**: secrets, API keys, your own AI
    keys, and tools allowed to run without asking.
  - A former member sees nothing of it.

## What is recorded

Each line records:

- the space;
- who made the change;
- what kind of change it was;
- what it changed (its id and its name at the time);
- the agent it concerns, if any;
- a few details.

It never records a secret's value, a document's text, a key, a trigger URL,
a callback URL or an endpoint.

| Kind (chip) | Changes |
|---|---|
| Agents | made (also duplicated, imported or added from the Gallery) · saved as vN, with which settings changed · brought back to an earlier version · moved to the trash · restored · deleted for good · an Auto-Optimize revision applied · memory cleared · sent to the Gallery · a test (eval) finished, with its score · a prompt version made live, a prompt deleted |
| Knowledge | a knowledge base made, edited or renamed, deleted, or taken out of an organization · a document added, replaced or removed · **a document that couldn't be loaded** |
| Tools & connections | a custom tool made, edited or deleted · an MCP server connected, edited, removed, signed in or out · an MCP tool approved or turned off |
| Schedules & webhooks | a schedule added, edited, paused, resumed or deleted, or **paused by Heedpilot** (after failed runs in a row, or when its maker lost access) · a webhook turned on or off, edited, given a new trigger URL, or **its callback paused by Heedpilot** · a website widget made, edited, turned on or off, given a new key, or deleted |
| Keys & access | a secret added, changed, turned on or off, deleted, or taken back as personal · an API key made, replaced or revoked · your own AI key added or removed · a custom tool or MCP tool allowed to **run without asking** |
| Team (organizations only) | the organization made · someone invited, joined, declined, left or was removed · an invitation taken back · a role changed · ownership handed over · an agent shared or unshared |

**Runs are not lines.** Each day has one line of runs (see below). Lines for
single runs recorded before this change (`run.*`) are no longer shown.

Most lines are written in the same transaction as the change itself, so a
change that fails leaves no line. A few are written by the workers:

- a document that couldn't be loaded;
- a test that finished;
- a schedule paused by Heedpilot;
- a webhook callback paused by Heedpilot.

Settings › Audit log is separate. It keeps the security of your account
(sign-ins, passwords and the like). Changes that also matter for security,
such as MCP approvals and tools run without asking, are recorded in both.

**History.** When this shipped, the last 90 days were filled in from what the
database already knew, and each of those lines is marked `from_records`. That
history is limited:

- An organization's agent versions are left out, because nobody recorded who
  saved them.
- Deleted prompts are left out, because nothing records which space they
  were in.
- Things deleted or edited before the change mostly show only as "made",
  because only their creation was dated.

**Retention.** Lines are kept for a year. A nightly job (`prune_activities`)
removes older ones in batches.

## The page

Two columns (docs/ACTIVITY_PLAN.md §10, direction B). On a phone the summary
comes first.

**Space:** the switch at the top (Personal or an organization, as on the
Dashboard and Analytics) changes the space for the whole app; the agent and
person filters, which belonged to the other space, are cleared. Switching
fetches everything the app shows again.

**Filters** (in the URL): period (7, 30 — the default — or 90 days) and agent
above; kind and person in the summary.

**The summary** (left):

- **Needs a look** — only when something is wrong now:
  - an agent whose every run has failed since a day in the period (3 or
    more), with the commonest reason; it opens those runs;
  - a knowledge base with documents added in the period that couldn't be
    loaded;
  - schedules Heedpilot paused, one line per agent;
  - a webhook callback Heedpilot paused.
- **How much changed:** "171 changes to 73 things", then each kind with its
  count and a bar. Choosing a kind filters the timeline; choosing it again
  clears it. Kinds with nothing are named in one line.
- **Who** (organizations only): each person with their count, a filter.
- **Runs** (not on phones): the period's runs and failed runs, both opening
  the Runs page.

**The timeline** (right, at most about 760 px wide):

- **Days** that changed something, newest first: "Today", "Yesterday",
  "Wed, Oct 14", with the day's runs ("41 runs · 14 failed") opening the Runs
  page for that day (`from`, `to`, `days=local`).
- **Quiet stretches:** days in a row that changed nothing are one dashed line
  — "Oct 16 – Today · nothing changed · 31 runs · 18 failed".
- **Lines:** one per person, kind and day, with the kind's icon (a warning
  sign when something failed) and its time span.
  - One thing changed: what happened to it — "Eval · Mailer: made, saved 4
    times, v2 → v5 and 15 tests run, 8 passed in full". Schedules, webhooks,
    widgets and tests are told on their agent.
  - Many things: counted — "Made 8 agents · ran 16 tests · saved 1 agent" —
    with a row under it for each thing with more to tell, and the things only
    made named together ("Made: Memory · Shop helper ×3, …"). Three rows show;
    "Show N more" opens the rest.
  - One kind of change that names its things: one line with the names —
    "added 2 secrets: QUOTES_PASSWORD, BANK_PIN".
  - In an organization the line starts with who did it; when it starts with a
    thing's name, the person is on a small line above.
- **Paging:** "Earlier changes" loads the next 100 changes; the end says
  "That's everything in the last N days".
- **Errors:** the page says it couldn't load and offers to try again.
- **Dashboard:** "What changed" shows the five latest lines, in every space;
  hidden when there is nothing to show.

## API

`GET /api/v1/activity` takes:

- `period=7|30|90`, or `start` and `end` (`YYYY-MM-DD`, at most 366 days);
- `tz` (an IANA time zone);
- `kind`, `agent_id`, `actor_id` (organizations only);
- `cursor` and `limit` (at most 200).

It returns:

- `items`: the newest first;
- `next_cursor`;
- `window`;
- `space`: the organization, `sees_access` and `everyone`;
- on the first page only:
  - `days`: `{date, runs, failed, succeeded}`;
  - `summary`: `changes`, `things`, `by_kind`, `people` (organizations) and
    `attention` (`failing_agent`, `documents_failed`, `schedule_paused`,
    `callback_paused`).

Runs are counted as the Dashboard counts them (`core/dashboard`), by the
viewer's days.

Errors:

- A bad period, range, time zone or kind returns 422.
- `kind=access` without the right to see it returns 403.

`GET /api/v1/org-activities` (the older feed) still answers. It now follows
the selected space instead of returning 400 outside an organization.

## Files

- Backend:
  - `core/activity.py`: kinds, visibility, window, lines, days;
  - `api/v1/activity.py`;
  - `utils/activity.py` (`record_activity`);
  - `models/activity.py`;
  - migrations `ac0…` (any space), `ac1…` (90 days from the records),
    `ac2…`;
  - `workers/tasks.py` (`prune_activities`);
  - tests: `tests/test_activity_pg.py`.
- Frontend:
  - `pages/activity.vue`;
  - `components/activity/` (`Summary`, `Day`, `Quiet`, `Line`, `Sentence`);
  - `components/dashboard/RecentActivity.vue`;
  - `utils/activity.ts` (the words, grouping and links);
  - `queries/useActivity.ts`;
  - `utils/runs.ts` and `queries/useRuns.ts` (`days=local`).
