# Schedules

An agent run at set times. Plan and history:
[`SCHEDULES_PLAN.md`](../SCHEDULES_PLAN.md) · test cases run on the main
account: [`schedules-test-cases.md`](schedules-test-cases.md). Every plan.

## 1. A schedule

`agent_schedules`: a cron (5 fields), an IANA time zone, a task (up to 10,000
characters), an optional name, and how results are sent. At most 5 per agent
and 50 per account; writes are limited to 60 an hour.

- **Cron**: no two runs within 5 minutes, checked over every run for 8 days
  from the start of today (so `0,1 * * * *` is refused whenever it is saved). A
  cron that never runs is refused.
- **Task variables**: `{{date}}`, `{{time}}`, `{{weekday}}`, `{{last_run_date}}`
  (the last successful run, `never` before one). They are filled in when the
  run starts, in the schedule's time zone. This is plain replacement and
  nothing is evaluated. The run keeps the task exactly as it got it.
- **Results**: always on the run page. Optionally emailed to the schedule's
  maker, either for every result or only for failures (§4).

`POST …/schedules/preview` returns the next three times, in the schedule's
zone and in UTC, and the task as the next run gets it. The dialog shows both
before saving.

## 2. Running — `workers/schedule_runner.py`

Every minute, `process_due` (under a 120 s Redis lock) takes the due schedules
in batches of 200. Each schedule is handled in its own savepoint, and the tick
stops after 90 s. For each schedule:

1. Its maker must still be able to use the agent (`can_use_agent`). That means
   their own personal agent, or an agent of an organization they are still in:
   as its owner, assigned to the agent, or as the agent's maker, in an active
   organization. Otherwise the schedule **pauses** (`access_lost`) and sends
   one notice.
2. If it is more than **half its interval late (at most an hour)**, it skips
   this time (`late`). A 9:00 report never runs at 15:00. The interval is the
   gap between the cron's own times around when it was due.
3. If its previous run isn't over (pending, running, or waiting for an
   approval), it skips (`still_running`).
4. If all the plan's concurrent runs are in use, it tries again each minute
   while it is still on time, then skips (`concurrency`). If there aren't
   enough credits and no own key for the provider, it skips at once
   (`credits`).
5. Otherwise it is claimed atomically (`next_run_at <= now`), so two ticks
   never make two runs. A run is made with the task filled in and enqueued
   after the batch commits.

A skip moves the schedule on to its next time and is recorded
(`skipped_count`, `last_skipped_at`, `last_skip_reason`). The first skip of a
streak sends one notice (`schedule_skipped`); the next run ends the streak.

A schedule's run is an ordinary run (`runs.schedule_id`): the same limits,
credits, approvals, webhooks and notifications. **Run now**
(`POST …/schedules/{id}/run`) makes one now, counted as the schedule's,
without changing its next time.

## 3. Failures

`on_run_ended` runs from the worker's end-of-run hook, once per run however
often the hook is called. It records `last_run_id`, `last_status` and the
count of failures in a row. After **5 failed runs in a row** (errors or
timeouts) the schedule pauses (`paused_reason = failures`, with the last error
in `paused_detail`) and sends one notice. Resuming starts afresh. Runs made
under a schedule's run (steps, delegation) don't count.

## 4. Sending results

With `deliver = email`, each run end (or only each failure) enqueues
`deliver_schedule_result` on the notifications queue. It emails the result to
**the schedule's maker only**:

- the text is escaped and cut at 8,000 characters, with a link to the run;
- at most 100 emails a day per person;
- nothing is sent when the account's emails are off, or when the agent or the
  account is gone.

To send results elsewhere, use the agent's `email_send` / `slack_notify`
tools or its webhooks.

## 5. Organizations

Leaving an organization, or being removed from it, pauses your schedules on
its agents in the same transaction (`pause_for_org_exit`). They no longer run
on its credits. The organization's owner sees every schedule on its agents and
may pause or delete them. Only the maker resumes or edits a schedule, because
it runs as them, and only while they can still use the agent.

## 6. API

| Method | Path | Scope |
| --- | --- | --- |
| GET | `/agents/{id}/schedules` | `schedules:read` |
| POST | `/agents/{id}/schedules` | `schedules:write` |
| PUT | `/agents/{id}/schedules/{sid}` | `schedules:write` (a null changes nothing; only `name` can be cleared) |
| PATCH | `/agents/{id}/schedules/{sid}/toggle` `{is_active}` | `schedules:write` (without a body it flips, as before) |
| DELETE | `/agents/{id}/schedules/{sid}` | `schedules:write` |
| POST | `/agents/{id}/schedules/preview` | `schedules:read` |
| POST | `/agents/{id}/schedules/{sid}/run` | `runs:create` |
| GET | `/runs?schedule_id=…` | `runs:read` |

`PATCH …/schedules/reorder` remains for older clients. Order never affected
running, and the UI no longer offers it.

## 7. Not done

- The admin Schedules page doesn't show pause or skip reasons yet.
- A schedule's maker can't be changed.
- A broader issue found here and left for its own change: `get_owned_agent`
  lets the maker of an organization's agent keep using it after leaving the
  organization. Schedules check membership themselves.
