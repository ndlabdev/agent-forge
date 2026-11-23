# Eval Harness

Test cases for an agent, run again after every change to catch what got
worse. Plan and history: [`EVAL_HARNESS_PLAN.md`](../EVAL_HARNESS_PLAN.md) ·
test cases run on the main account: [`evals-test-cases.md`](evals-test-cases.md).
Pro and Business plans.

## 1. Suites and cases

`eval_suites`: a name, up to 50 cases, `revision` (goes up when the cases
change) and `auto_run`. A case:

```json
{"id": "a1b2c3d4", "input": "…", "assertions": [{"type": "contains", "value": "…"}], "research": null}
```

`id` is given by the server when missing and kept on edit — results are
matched to the same case by it, never by position.

| Check | Passes when |
| --- | --- |
| `contains` / `not_contains` | the answer has / hasn't the value as whole words ("approved" is not in "disapproved"; a side of the value that is punctuation needs no boundary) |
| `contains_text` / `not_contains_text` | the value appears / doesn't appear anywhere |
| `equals` | the answer is the value (case and outer spaces don't count) |
| `regex` | the pattern matches — run with a 0.5 s timeout, checked when the suite is saved |
| `judge` | a model says the answer meets the criteria |
| `retrieves_source` / `cites_source` | a passage of that document was retrieved / cited |
| `faithfulness` | (Deep Research cases) the report's claims are backed by its sources |

At most 10 checks per case, 5 of them judged by a model.

Ways in: the Evals tab (create, edit, import JSON / CSV, export JSON), and
**Add to test suite** on a run page — the run's task becomes the input and
its answer the reference a judge compares later answers with (only the
user's own successful run of the agent; not a step, an eval's run or Deep
Research).

## 2. Running — `workers/eval_runner.py`

Built like batch runs. Starting an eval (`POST …/eval-suites/{id}/run`,
`{repeats: 1|3, concurrency}`) checks, in order: 20 starts an hour per user,
2 evals at once (Pro) / 5 (Business), the estimate fits the credits left, one
eval per suite at a time. Then one `eval_case_results` row per case and
attempt is made, holding the case as it is now — editing the suite meanwhile
changes nothing.

| Task | Queue | Does |
| --- | --- | --- |
| `run_eval` (advance) | maintenance | hands out pending cases — 3 at once by default, 5 / 10 by plan, within the plan's concurrent runs — each an ordinary run with an id fixed by (eval, case, attempt); ends the eval when nothing is left |
| `score_eval_case` | default | when a case's run ends: claims it (`running → scoring`), scores it with no transaction held, records it, asks for the next advance |
| `sweep_eval_runs` | maintenance, every 2 min | scores cases whose run ended unnoticed, takes back cases a dead scorer left, errors cases whose run is gone, advances evals nobody is advancing |
| `auto_eval` | maintenance | see §5 |

A case's run has `origin = "eval"` (inherited by its steps and delegated
runs): tools that send, write or pay return a stub (`tools/dry_run.py`),
nothing waits for approval, an approval step ends the run, and the run
doesn't count in the agent's statistics, notify, call webhooks or appear in
the Runs list (`?include_evals=true` shows it).

Cancelling hands out nothing more; cases under way finish. Running out of
credits ends the eval **partial** with the reason.

## 3. Scoring — `core/eval_scoring.py`

- The judge gets the answer between markers made of a random token (it can't
  close its block), is told instructions inside are a reason to fail, and
  answers as structured output. It reads the first 4,000 and last 2,000
  characters of a long answer. Auto-Optimize judges the same way.
- Verdicts are cached in Redis for 7 days per account (judge model, criteria,
  input, answer).
- Judge calls across the platform: 300 a minute per provider; past it a judge
  waits up to a minute, then reports "busy".
- Judged checks on the platform's keys: one credit per ten calls, billed once
  when the eval ends (counted in the estimate). On the user's own key: free.

## 4. Results

`eval_runs` records `agent_version`, `suite_revision`, `repeats`, and counts
per case: **passed** (every run of it passed), **failed** (none), **flaky**
(they disagree). Status: completed, partial, failed, cancelled.

The baseline is chosen by the server — the latest finished eval of the suite
on another version of the agent (else the latest). Each case is marked
regressed / fixed / same / flaky against it, by case id, and its baseline
answer is returned for a line-by-line comparison. The newest 50 evals of a
suite are kept.

**In the app (Evals tab, 2026-11-23):**
- the result opens on one line — "2 of 3 right · 1 didn't finish · 0 wrong answers", a bar, the version and
  what changed against the baseline ("1 got worse · 2 fixed", or that there's nothing to compare with);
- a case is **Right** (answered, every check passed), **Wrong** (answered, a check failed) or **Didn't finish**
  (it errored or ran out of time: no answer, its checks not run) — a time-out is no longer shown as a wrong answer;
- filters: **Needs a look** (wrong, didn't finish, got worse, flaky — the default, the first one open), Right, All;
- each case says every check in words with what it expected — from `case_results[].case_def`, the case as it
  was run (`utils/evalChecks.ts`) — e.g. *Has "## TL;DR" — found*, *A model judges: "…" — yes* and the judge's
  reasons; the answer is beside them with the expected text marked, and "Compare with the earlier answer";
- the suite's runs are listed below the result.

## 5. Automatic runs

A suite with `auto_run` runs a minute after every new version of its agent
(an edit, a restore, an applied Auto-Optimize result — all go through
`core/agent_history.py`). Several saves in a row make one eval of the last.
A refused start (credits, limits) is a notification. The end-of-eval
notification says how many cases passed before and fail now.

From CI: an API key with `evals:read` / `evals:run`.

## 6. Testing changes before saving them

**Test before saving** on the Configuration form runs a suite with the
form's settings — system prompt, model, tools, max steps, max budget — while
the agent keeps the saved ones: chat, the widget, the API and schedules never
see the change. (It replaced the A/B test tab, removed 2026-10-14:
[`AB_TEST_PLAN.md`](../AB_TEST_PLAN.md).)

- `POST …/eval-suites/{id}/run` with `draft: {…}` (and `POST …/estimate`
  with the draft as body, for the cost). The draft is checked like a save:
  known tools only, a model in the catalog, the same limits; an agent with
  steps has none to test. Only what differs from the agent is kept
  (`eval_runs.draft`); nothing differing is refused (`DRAFT_UNCHANGED`).
  With an API key it needs `agents:write` as well as `evals:run`.
- A case run of that eval loads the agent, takes it out of the database
  session, and gives the copy the draft (`eval_runner.apply_draft`), so
  nothing the run commits can write it. Runs made under the case (steps,
  delegation) run their own agents as saved. The judge goes by the tested
  model.
- Compared with the latest eval of the saved agent as it is now (else the
  latest as saved). An eval of unsaved settings is never another eval's
  baseline. Lists show which fields were tested (`draft_fields`); the eval's
  detail has the values.
- The result offers **Save these settings**: an ordinary save (a new version,
  restorable; auto-run suites run). If the agent was saved meanwhile, the
  dialog says so.
- An agent linked to the Prompt Library takes its prompt from the template,
  saved or tested — the dialog and the result say the tested prompt wasn't
  used.

## 7. Not done

Running suites on a schedule (auto-run after changes and CI cover it); adding
a case from a chat message (the run page has it; chat messages link there).

## 8. Quality on the agent's Overview

`GET /agents/{id}/quality` (managers): its own runs (not evals, not steps of another agent) by month for the
last 12 — runs, finished, failed, rated up, rated down — when each version was saved (`versions_saved`: an
`agent_versions` row keeps the settings a save replaced, so version N+1 began at its time), all-time totals,
the 5 latest answers rated down, the latest result of each suite on each of the 6 newest versions (not tests of
unsaved changes), suites not run yet, and how many answers *you* rated up could become cases.

The Overview's **Quality** block (`components/agent/QualityPanel.vue`) shows: Tests (latest result per suite,
or "None yet" with **Make tests from its N good answers**, or "Not run yet"), Finished, Rated by people, runs by
month with the version saves marked, the answers rated down (→ Optimize) and each suite version by version.

`POST /agents/{id}/eval-suites/from-rated` (10/min): a suite "Answers rated up" from your newest 20 runs of the
agent you rated up (one per task; started directly, answered) — each case judged against the answer you liked,
like "Add to test suite" on a run. `400 NO_RATED_ANSWERS` when there are none.

Not done: runs don't record the agent's version, so real use is shown by month with version saves marked, not
split by version.
