# Notifications

What Heedpilot tells you in the app: a run failed, a tool waits for your
approval, an alert went off, a schedule paused, an MCP server stopped working,
a prompt or a Gallery listing changed. The plan and the decisions behind it
are in [`docs/NOTIFICATIONS_PLAN.md`](../NOTIFICATIONS_PLAN.md).

## Where you see them

- **The bell**, at the top right of every page's bar, after "Showing" (the
  space), on a phone too (`components/AppNavbar.vue`). Its count is what's
  unread (red when some need you). The popover shows:
  - what needs you first;
  - then the latest;
  - each one click from where it leads.

  The sidebar's **Notifications** entry shows the unread count too.
- **The Notifications page**:
  - **Groups**, with unread counts:
    - **Needs you:** approvals, alerts, schedules or webhooks that stopped,
      MCP servers down, credits.
    - **Runs:** done, failed, schedules skipped, batches, evals,
      optimizations.
    - **Updates:** prompts, the Gallery, tools and knowledge bases removed.
    - **Account:** access, your organization.
  - **Search** (title or body), **an agent**, **unread only**. `?group=` is in
    the URL.
  - **A section a day**, in your time zone. Repeats are one line, "×4": the
    same kind, about the same agent (or with the same title), on the same day.
  - **On each line:** opening it marks it read and goes where it's about. Its
    menu marks it read, or turns its kind off in the app (with Undo).
  - **Mark all read** (of the group shown), and **Delete the read ones**.
- **Pop-ups (toasts)**, as they happen:
  - for what needs you, and for runs;
  - not for a step of a multi-step run, nor for a kind turned off;
  - each with **Open**.
- **Settings › Notifications › Shown in the app**: every kind, by group, with
  a switch. A kind turned off is still made, and still emailed or pushed where
  those are on (per agent, per alert rule). It is just not listed or counted.

## How it works (`core/notify.py`)

- **KINDS: one catalogue of every kind made.** Each has a group, a label, an
  icon and a tone. `GET /notifications/kinds` gives it to the app.
  `tests/test_notify_pg.py` fails if code makes a kind that isn't in it.
- **Where one leads (`link_for`).** A notification uses the `link` set by the
  place that made it when that place knows best:
  - an alert's incident (`/alerts?incident=…`);
  - an approval (`/approvals/{id}`);
  - an MCP server;
  - a prompt.

  Otherwise its kind, agent and run give the link:
  - a run: its page;
  - a schedule: the agent's Schedules tab;
  - credits: `/alerts#credits`;
  - and so on.

  Older notifications get their link this way too.
- **Live.** Whatever commits a `Notification`, an SQLAlchemy hook (after
  flush, collected; after commit, sent; on rollback, dropped) publishes it on
  the person's `user:{id}` channel. This is the **pub/sub** Redis the
  `/notifications/ws` socket listens on. Every kind is live now, not only runs.
  - The channel keeps no backlog, so each time the socket reconnects (a token
    refresh, a restart) the app fetches the counts and lists again.
  - A notification made with `_live = {...}` adds those fields to what is
    sent: a step's run sends `pipeline_step`, so it doesn't pop up.
- **Kept.** Each person keeps their newest 500, none older than 90 days. The
  `prune_notifications` beat task runs daily at 04:41 UTC.
- **Plain text.** Titles and bodies are stored as text. The app shows them as
  text, and an email escapes what it uses. They used to be HTML-escaped, so
  people read `Couldn&#x27;t`.

## API (`/api/v1/notifications`, signed in)

| Method | Path | What |
|---|---|---|
| GET | `` | Repeats put together. Takes `group`, `kind`, `agent_id`, `q`, `unread_only`, `tz` (IANA), a cursor and `limit` (≤ 50). Each item has `count`, `unread` and `ids`; `meta.groups` has the counts. Kinds turned off are left out |
| GET | `/unread-count` | `{count, needs}`, less the kinds turned off |
| GET | `/kinds` | The catalogue, and the kinds you turned off |
| PUT | `/mutes` | `{kind, muted}` |
| PATCH | `/read` | `{ids}` (≤ 500): marks them read, yours only |
| PATCH | `/read-all` | `?group=`: all, or a group |
| DELETE | `/read` | Deletes the ones already read |
| PATCH | `/{id}/read` | One |
| WS | `/ws` | The live channel |

## Migration `nt1n2o3t4i5f`

- Adds `notifications.link` and `users.notification_mutes`.
- Turns HTML entities in old titles, bodies and paused schedules' details back
  into their characters.
- Removes the double period from "schedule paused" notifications.

It was tested on a copy of the dev data, both ways: 15 escaped and 6 doubled
periods went to 0.

## Tests

- **`tests/test_notify_pg.py`:**
  - the catalogue is whole, and where each kind leads;
  - the live hook: committed is sent, rolled back is not, and it goes to the
    pub/sub Redis;
  - what is kept;
  - grouping by day in the viewer's time zone;
  - groups, search, paging;
  - kinds turned off;
  - marking read (yours only), deleting the read ones.
- Mutations of the guards were caught.
- **E2E on the demo account, in the browser:**
  - the bell on any page;
  - the page's groups and plain text;
  - Needs you, search;
  - a kind turned off, then undone;
  - repeats marked read;
  - a rule made on the Alerts page whose alert, made by the real beat task,
    popped up live;
  - Settings;
  - deleting the read ones.
- Axe is clean at 1440 and 390, light and dark.

## Not yet

- An email or push setting by kind: those stay per agent (run notifications)
  and per alert rule.
- MCP servers that are down are one line per server per day, not "4 servers
  down".
