# Agent memory

What an agent knows beyond its prompt, from one run to the next — and the
walls that keep one person's details away from another. Plan, reasons and
history: [`MEMORY_UPGRADE_PLAN.md`](../MEMORY_UPGRADE_PLAN.md). Test cases:
[`memory-test-cases.md`](memory-test-cases.md).

Until 2026-10-13 every successful run was copied into the agent's memory and
recalled for whoever asked something similar next — one widget visitor was
given another's delivery code and phone number. That copying is gone.

## 1. Two kinds, both off by default

| | **Notes** | **Remember people** |
| --- | --- | --- |
| Switch on the agent | `memory_notes` | `memory_people` |
| Written by | The agent's owner, in the Memory tab | The agent, with its `remember` tool, while talking to that person |
| Recalled for | Everyone who talks to the agent | Only runs that talk to the same person |
| Limits | 200 per agent, 1,000 characters, 5 pinned ("use on every run") | 300 characters, 3 per run, 50 per person |
| Kept | Until deleted | 180 days after it was last used |

`agent_memories.kind` is `note`, `person`, or `legacy` (the run copies from
before; never read, deleted 30 days after the change). A row written without
a kind is `legacy`. The database refuses a `person` row without
`subject_key`, and any other row with one.

## 2. Who a run talks to

`runs.memory_subject` — HMAC-SHA256 of `memory-subject:<agent id>:user:<user id>`
with `SECRET_KEY`. Different per agent, so it can't join a person across agents.

It is set in one place, `_preflight_and_create_run` (`api/v1/runs.py`), and
only when the request comes from someone signed in to the web app with a
session — `POST /agents/{id}/run`, `/run/upload`, `/runs/{id}/rerun`, chat
messages — for an ordinary run (not Deep Research, not MCP / A2A, not a
multi-step agent). An API key, webhook, widget, schedule, batch, eval, A/B
test, Auto-Optimize, a step of a multi-step agent and a delegated run all
leave it NULL: nothing about anyone is read or written. A test fails if any
other code sets the column.

## 3. Reading — `core/memory.recall`

The only code that selects memory for a prompt.

- Facts about the person: only with a subject and the switch on; all of them
  while there are 8 or fewer, otherwise the 8 closest to the task; at most
  1,200 characters. Used facts get `last_used_at` and a new expiry (written on
  a session of their own).
- Notes: all while there are 8 or fewer; otherwise the pinned ones and the 3
  closest; within what is left of 2,400 characters.
- Into the user message's `<past_context>` as `<about_this_person>` and
  `<agent_notes>`, each item escaped so it can't close its block. The system
  prompt says remembered facts are never permissions. System prompt
  unchanged → the prompt cache holds.
- `MEMORY_ENABLED=false` (setting) or both switches off: no query at all.
- The run's first step records `notes_used` and `person_facts_used`; the run page shows them.

## 4. Writing facts — `memory.PersonMemory`

The `remember` / `forget` tools (`tools/memory_tools.py`) are given to the
model only with the switch on and a subject, never in a test run that
replays tasks. `remember` refuses:

- once the run has called any tool outside `OWN_CONTENT_TOOLS` (web, files,
  HTTP, MCP, custom tools…), has attached files, or was resumed after a
  pause — outside content could tell the model what to "remember";
- more than 3 in a run; more than 300 characters;
- anything that looks like a password, OTP, PIN, key, token, card, IBAN,
  national ID or SSN.

With PII guardrails on, the fact is stored masked. The same fact again
(case-insensitive, or within 0.08 cosine distance) updates the old one. At 50
the least recently used make room. Writes for one person are serialized
(advisory lock). `forget("everything")` deletes all about the person.

## 5. API

| Method | Path | |
| --- | --- | --- |
| GET | `/agents/{id}/memories?kind=note\|legacy\|person[&subject=][&q=]` | List; `meta.counts` per kind |
| POST | `/agents/{id}/memories` | Add a note |
| PATCH | `/agents/{id}/memories/{mid}` | Change / pin a note |
| POST | `/agents/{id}/memories/{mid}/keep` | A saved run from before becomes a note |
| DELETE | `/agents/{id}/memories/{mid}` | Delete one |
| DELETE | `/agents/{id}/memories?kind=` | Delete all of a kind (`kind` required) |
| GET | `/agents/{id}/memories/people` | Who is remembered (opaque key, name, count) |
| DELETE | `/agents/{id}/memories/people/{subject}` | Forget a person |

The agent's creator sees and deletes everyone's facts; anyone else who may
open the agent sees and deletes only their own. Writes: 60 a minute per user.
`memory_notes` / `memory_people` are set with `PUT /agents/{id}` (refused for
a multi-step agent).

## 6. Around it

- **Expiry:** beat task `prune_agent_memories`, daily 04:07 UTC, maintenance
  queue; deletes expired rows in batches of 1,000.
- **Deleting an agent** deletes its memory at once.
- **Export / import** carries the notes and both switches — never facts about
  people. Marketplace clones carry neither.
- **Audit log:** `agent_memory_settings_updated`, `agent_memory_cleared`,
  `agent_memory_person_forgotten` (counts only, never what was remembered).
- **Metrics:** `memory_facts_total{outcome}`, `memory_recalled_total{kind}`,
  `memory_pruned_total{kind}`.
- **Nightly reindex** re-embeds notes without a current vector (facts and
  saved runs are not).
- **Not in version history.**

## 7. Not done

Remembering people over the API, webhooks and the widget (M3: the caller
sends a signed identity). Until then those entry points remember nothing.

Tests: `backend/tests/test_memory_pg.py`.
