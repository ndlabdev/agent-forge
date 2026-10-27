# Alerts (Insights › Alerts)

Alerts tell you when something is wrong with your agents: a run fails over
and over, too many runs fail, runs get slow, an agent spends too many credits,
or an agent stops running. In your own space, the page also holds your credit
alerts (low balance, monthly budget).

The plan and the decisions behind it are in
[`docs/ALERTS_PLAN.md`](../ALERTS_PLAN.md).

## The page

The page follows the space selected in the app (the "Showing" switch). It has
four sections, top to bottom.

1. **Needs attention.** Each open incident shows:
   - what is wrong and since when;
   - why (the commonest reasons its runs failed in 30 days);
   - its failed runs a day, for 30 days;
   - when it last told you;
   - **See failed runs** (the Runs page, filtered), **Open agent**, and
     **Snooze**: for an hour, for a day, or until it ends.

   With nothing open, it says so, and when the rules were last checked. An
   alert's email links to its incident (`/alerts?incident=…`).
2. **Rules.** Each rule is a sentence ("Price Checker: more than 10% of runs
   fail within 30 min"), with:
   - where it stands: Firing, OK with its number now, No runs since …, Snoozed
     until …, Off;
   - how it tells you;
   - an on/off switch.

   Below the rules: the busiest agents (10+ runs in 30 days) that no rule of
   yours names, each one click from a new rule on it.
3. **History.** Incidents that ended, newest first, each with how long it
   lasted. The alerts sent before incidents existed are summed per rule (see
   Q2 below).
4. **Credits** (your own space only). The same settings as Settings › Usage
   alerts:
   - tell me when my credits drop to N;
   - stop runs when this month's spending reaches N, with a warning at 80%;
   - in the app and/or by email.

**A new rule** starts from one of six kinds, then a sentence to fill in, then
how to be told:

| Kind | Metric |
|---|---|
| Fails runs in a row | `consecutive_failures` |
| Too many runs fail | `error_rate`, with a minimum of finished runs |
| Runs get slow | `avg_duration` |
| Spends too many credits | `credits_per_day` |
| Stops running | `run_count` fewer than 1, on one agent |
| Runs too often | `run_count` more than N |

For how to be told, you choose:
- in the app and/or by email;
- remind every hour, 6 hours, day, or never;
- whether to say when it's over.

Beside the form, **On the last 30 days** replays the unsaved rule on real
runs. It shows:
- whether it would be firing now;
- how many times it would have gone off, and on which agents;
- how many runs it counted.

Editing a rule keeps what it watches and its agent. Its page also lists its
incidents.

## What a rule counts

- **Whose runs.** The runs its owner sees: their own, and everyone's on an
  agent they manage.
- **Which agents.** The agents of the rule's space. A rule names one agent, or
  watches each agent of the space on its own: one incident per agent.
- **What is left out.** Eval runs, and the runs a run makes for its steps or
  delegations. A stopped run neither breaks nor extends a streak, and is not
  in an error rate.
- **Spending** (credits a day, provider $ a day) counts every run that spent,
  steps included. A step's parent spends nothing itself.
- **Error rate** needs at least `min_runs` finished runs (5 by default): 1
  failure of 1 run isn't a trend.
- **A streak** is counted from the latest run that succeeded, by when runs
  ended (or began, for a run with no end time). Checks look back 30 days. When
  an incident begins, its whole length is counted: Meeting Summarizer, 1,787
  runs in a row since Mar 3.
- **Plans.** Rules of a Free account (or of an organization on Free) are not
  checked.

## Incidents

`core/alerts.py` holds all of it. The `evaluate_alert_rules` beat task checks
every rule every 2 minutes, under a Redis lock, one savepoint per rule. Each
check measures the rule per agent:

- **The condition begins to hold.** An `AlertIncident` opens, and its context
  is saved with it:
  - the agent's name;
  - its runs and failures in 30 days, and the top 3 reasons (`run_reasons`);
  - its 5 latest failed runs;
  - for a streak, when it began and how long it is;
  - its last run;
  - its schedules still on.

  It is told once: an `AlertEvent` of kind `started`, a notification
  (`alert_triggered`), and an email if asked for.
- **It still holds.** The incident's value and worst value are updated; a
  streak only grows. If the rule's reminder interval has passed (and the
  incident isn't muted), the context is refreshed and a `reminder` is told.
- **It no longer holds** (or there is nothing to measure). The incident ends.
  If the rule asks, and someone was told it began, `resolved` is told (a
  notification `alert_resolved`). An incident about an agent that was deleted
  ends without a word.
- **The rule is snoozed** (`muted_until`). Incidents are kept and nobody is
  told. One that began while it was snoozed is told as `started` once the
  snooze ends.
- **The rule is turned off.** Its open incidents end without a word.

A partial unique index allows one open incident per rule and agent. The rule
keeps where it stands (`state`: ok / firing / quiet, `last_value`,
`last_checked_at`).

Emails go out after the commit, all at once.

## API (`/api/v1/alerts`, signed in)

| Method | Path | What |
|---|---|---|
| GET | `/rules` | Your rules in the selected space (`?agent_id=`: on that agent, any space), each with `state`, `open_incidents`, `last_run_at` |
| POST | `/rules` | A rule in the selected space. Pro/Business; 20 at most; 10 an hour. Its agent must be of the space (`AGENT_NOT_IN_SPACE`); "stops running" needs an agent |
| POST | `/rules/preview` | The unsaved rule on the last 30 days (30 a minute; at most 50,000 runs) |
| GET / PATCH / DELETE | `/rules/{id}` | Read, change (not its metric or agent), delete |
| POST | `/rules/{id}/snooze` | `{minutes}` up to a week; 0 wakes it |
| GET | `/incidents` | `?state=open\|ended\|all`, `agent_id`, `rule_id`, `since_incidents`, a cursor; open first |
| GET | `/incidents/{id}` | With what was told along the way |
| POST | `/incidents/{id}/mute` | `{muted}`: reminders off (its end is still told) |
| GET | `/summary` | Open incidents, rules (and how many are on), not-watched agents, the older alerts per rule, the space's plan |
| GET | `/events`, `/stats` | The alerts as sent, and counts (kept for older clients) |

`/usage-alerts` (GET, PUT) holds the credit alerts. Those are checked when a
run starts (`_check_usage_alerts`), with a 24-hour cooldown.

The Dashboard's "Needs your attention" counts open incidents (`alerts_open`).

## Migration `al1i2n3c4d5t` (Q2)

- Rules got their space from their agent.
- The 794 alerts sent before incidents were put together into the incidents
  they were part of: 66. Alerts of a rule less than twice its cooldown apart
  (plus 10 minutes) make one incident. Its first alert is `started`, the rest
  are reminders.
- Nothing was deleted. Those incidents say `{"migrated": true}` and keep the
  old words.

## Tests

- **`tests/test_alerts_pg.py`:**
  - what a rule counts;
  - begin, remind, end;
  - per agent and per space;
  - snooze and mute;
  - "stops running";
  - a whole streak;
  - the API by space;
  - preview, summary, older alerts.
- **`tests/test_alerts_simulate.py`:** the replay. 50,000 runs replay in
  under 0.1 s.
- Mutations of each guard were caught.
- **E2E on the demo account, all in the browser:**
  - rules made from the page;
  - an incident opened by the real beat task;
  - snoozed until it ends;
  - a rule turned off and on;
  - a rule's page;
  - credit alerts saved;
  - the agent's own tab.

## Not yet

- No webhook or Slack channel (Q5: later).
- Rules are yours. There are no rules shared by an organization.
- A rule's metric and agent can't be changed: make a new rule.
