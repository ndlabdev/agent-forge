# Pricing & Credits

> Last revised: 2026-11-23 (model lineup ml1n2u3p4n5; runs charged for their model use). The numbers the pricing pages show (billing page,
> landing page, `/pricing`) live in
> [frontend/app/utils/plan-limits.json](../frontend/app/utils/plan-limits.json);
> `backend/tests/test_pricing_sync.py` fails when they drift from the backend
> constants that enforce them. The wording is in
> [frontend/app/utils/plans.ts](../frontend/app/utils/plans.ts). Change both,
> and this doc, together.

## Plan allowances

| Plan | Price | Credits | $/credit |
|---|---|---|---|
| Free | $0 (one-time signup grant) | 150 | — |
| Pro | $24 / month | 1,200 | $0.020 |
| Business | $59 / month | 4,000 | $0.015 |

## Credit cost per model (DB-driven, `ai_models.credit_cost`)

The least a run costs (a long run costs more — next section).

| Model | $ in / out per 1M | Credits / run | Plan |
|---|---|---|---|
| Gemini 3.5 Flash-Lite | 0.30 / 2.50 | 1 | Free |
| Claude Haiku 5.5 | 0.10 / 0.50 (0.50 / 2.50 over 100K input) | 1 | Free |
| GPT-6 Luna | 0.10 / 0.50 (2x / 1.5x over 272K) | 1 | Free |
| Claude Sonnet 5.5 | 2 / 10 | 3 | Pro+ |
| Gemini 4 Hydrogen | 1.50 / 7.50 | 3 | Pro+ |
| GPT-6.1 Terra | 1 / 5 (2x / 1.5x over 272K) | 3 | Pro+ |
| GPT-6.2 Sol | 2 / 10 (4 / 15 over 272K) | 3 | Pro+ |
| Claude Opus 5.5 | 4 / 20 | 5 | Pro+ |
| Gemini 4 Carbon | 4 / 20 (its price from 2026-12-01) | 5 | Pro+ |
| Claude Fable 5.2 | 8 / 40 | 12 | Business (`ai_models.min_tier`) |
| GPT-6.2 Astra | 8 / 40 (16 / 60 over 272K) | 12 | Business |

Auto routing never picks a model above 5 credits (`llm_router.AUTO_MAX_CREDITS`):
Fable and Astra run only for an agent set to one.

GPT-6 goes through OpenAI's Responses API (`core/providers/openai_responses.py`,
stateless, encrypted reasoning sent back each turn) — on chat completions it
takes tools only without reasoning, and 6.2 Sol / Astra not at all.

Google counts quota per model: a free-tier key has none for Gemini 4 Carbon
("limit: 0") and Hydrogen answered 503 on it. The platform's Google key must be
a paid one for Gemini 4. A quota error that names one model marks that model
out (`provider_health.mark_model_out`), not all of Google.

## A run is charged for its model use (2026-11-23)

Credits per run alone lost money on long runs: a run was charged 1–5 credits
however many tokens it used, and an agent's cost limit (`max_budget`) can be
up to $10. Now ([backend/app/core/run_billing.py](../backend/app/core/run_billing.py)):

- **Charged** = max(the model's credits, ceil(model cost ÷ `CREDIT_VALUE_USD`)),
  `CREDIT_VALUE_USD = $0.01` — below what a credit sells for on every plan
  and pack (Business $0.0148, the least; `tests/test_run_billing.py` checks
  this against plan-limits.json). Generated images are left out: each is
  charged its own credits by the tool.
- The extra is taken when the run ends, as a second `deduction`
  (`reference_id = <run id>:over`), never below a zero balance.
- **A run may spend only what its payer can pay**: its cost limit is the
  agent's or what the credits left (plus the ones reserved) cover, whichever
  is less. Out of credits it stops with "Not enough credits to go on".
- **A run stopped at its cost limit is charged** for the work it did (it was
  refunded before — so the most expensive runs were free). Stopped by a person
  after it worked: charged the same way.
- With your own key: nothing, as before.

So every credit spent on a model pays for its model use, on any plan.

## Run on a list (2026-11-24)

A row of a list (a batch run's task, single-step agent) isn't charged its
model's credits: it costs `LIST_ROW_CREDITS` (0.1) + model cost ÷
`CREDIT_VALUE_USD`. The list keeps the sum with its fractions
(`batch_runs.due_credits`) and takes the next whole credit of it as rows end
(`charged_credits`) — so a list comes to ceil(sum), at least 1, and nothing is
settled at its end (a list that is stopped or cancelled is paid up).
A row holds 1 credit while it runs; a failed row costs nothing; what couldn't
be paid stays due and is taken with a later row. An agent with steps: its
steps' runs, priced as ever. Your own key: nothing.

| 500 rows | One run each (before) | Now |
|---|---|---|
| ~$0.0002 a row (GPT-6 Luna) | 500 credits | ~60 |
| ~$0.02 a row (Sonnet 5.5) | 1,500 credits | ~1,050 |

## Daily usage envelope (approx.)

| Plan | Flash runs / day | Sonnet runs / day | Opus runs / day |
|---|---|---|---|
| Free (150 total) | 150 total | — (fast models only) | — |
| Pro (1,200 / mo) | 40 | 13 | 8 |
| Business (4,000 / mo) | 133 | 44 | 26 |

## Margin model (2026-11-23)

A credit buys at most $0.01 of model use (above), and sells for $0.020 on Pro,
$0.0148 on Business and $0.037–0.05 in packs. So the model cost of a plan used
to the last credit is at most 50% of Pro's price and 68% of Business's —
whatever the models and however long the runs. Short runs on their model's
credits cost far less: a typical run (15K in / 1.5K out, no cache) is $0.002 on
Haiku 5.5, $0.045 on Sonnet 5.5, $0.09 on Opus 5.5.

Not counted: Free credits (150 once, at most $1.50 of model use), payment fees,
hosting, failed runs (refunded), and embeddings / guard-model calls.

## Why these numbers (2026-05 revision)

Earlier allowances (Free 100 / Pro 600 / Business 1,800) put Pro at
~$0.12/Sonnet-run — well above the industry psychological threshold where
users start preferring raw API access (~$0.05). The current revision
targets:

- **Pro**: $0.06 / Sonnet run → "premium fine" zone, comparable to Stack AI
  and Bardeen, while keeping 77% gross margin.
- **Business**: $0.045 / Sonnet run → comfortable team-scale daily use.
- **Free**: 150 credits → ~150 runs on the fast models (Free can't pick Sonnet or Opus: `llm_router.select_model`).

Aggressive expansion (Pro 2,000 / Business 6,000) was rejected because:
1. Opus usage shift would push margins to ~50%, risky without brand power.
2. Once set, customer expectation is hard to walk back without backlash.
3. Conversion data after this revision will inform the next bump (or
   add-on packs).

## Deep Research (`runs.mode = "research"`)

Research makes 10–60+ LLM calls (planning, reading pages, writing), so it
reserves the model's run credits × a depth multiplier
(`backend/app/core/research/profiles.py`):

| Depth | Multiplier | Flash-Lite (1 cr) | Sonnet (3 cr) | Plans |
|---|---|---|---|---|
| quick | ×5 | 5 | 15 | Free, Pro, Business |
| standard | ×12 | 12 | 36 | Pro, Business |
| deep | ×25 | 25 | 75 | Business |

Measured on Gemini 3.5 Flash-Lite (quick): ~12 calls, ~28k tokens, ≈ $0.02
provider cost per report — 5 credits (≈ $0.08–0.10) keeps a margin. Refunded
on error / timeout / no usable sources, like any run; BYOK runs reserve
nothing (source selection and note extraction still use the platform's
`RESEARCH_FAST_MODEL`). Plans per depth: `RESEARCH_DEPTHS_*` settings.

Research started by the `deep_research` tool, a workflow research step or an
eval research case is priced the same way (its own child run, plan depths
enforced at run start); the faithfulness judge in evals is platform-paid.

## AI image generation (`image_generate`)

Images cost the platform real money per image (provider list price ≈ $0.01–0.20
depending on model and quality), far more than a run's model credits — so they
are billed separately, by the tool itself (`backend/app/core/image_billing.py`):

| | Free | Pro | Business |
|---|---|---|---|
| Images / day on platform keys | 0 (not included) | 30 | 200 |
| Credits / image: low · auto/medium · high | — | 2 · 3 · (high → medium) | 2 · 3 · 6 |
| Own OpenAI / Google key (BYOK) | unlimited, no credits | unlimited, no credits | unlimited, no credits |

- 1 credit ≈ $0.02 (Pro: $24 / 1,200) — $0.015 (Business), so 3 credits
  cover a ~$0.04 standard image with margin. Gemini ignores quality and is
  always billed as standard.
- Credits are taken before generating (atomic balance check) and the unused
  part refunded (images not produced, storage failure). They are **not**
  refunded if the run fails later — the images were made and paid for.
- Org agents bill the org pool and use the org's plan.
- `run.credits_used` = model credits + image credits.
- All numbers are settings: `IMAGE_GEN_CREDITS_*`, `IMAGE_GEN_DAILY_LIMIT_*`,
  `IMAGE_GEN_HIGH_QUALITY_TIERS`; the estimated USD per image for run cost is
  `IMAGE_GEN_*_COST_PER_IMAGE`. Keep Plans.vue in sync.

## Credit refunds and re-runs

- Engine refunds reserved credits on **timeout** or **error** status —
  see `_release_credits` in
  [backend/app/workers/tasks/credits.py](../backend/app/workers/tasks/credits.py) —
  except a run stopped at its cost limit, which is charged (above).
- A **successful** run with an unsatisfying answer keeps the deduction;
  re-running via `POST /runs/{id}/rerun` is treated as a brand-new run and
  costs credits again. Consider this when documenting customer support
  policy.

## Where to change allowances

| What | Where |
|---|---|
| Free signup grant | `User.credits` default + alembic migration |
| Pro/Business monthly | `PLAN_CONFIG` in `billing.py` |
| UI numbers (cards, comparison table, landing, /pricing) | `frontend/app/utils/plan-limits.json` (checked by `tests/test_pricing_sync.py`) |
| UI wording | `PLANS` and `COMPARE` in `frontend/app/utils/plans.ts` |
| Image credits / daily caps | `IMAGE_GEN_*` settings + `plan-limits.json` |
| Model credit costs | `ai_models.credit_cost` + `CREDIT_COSTS` in `plans.ts` (a snapshot, not tested) |

All must move together. The low-balance warning in `BalanceCard.vue`
is computed at 20% of the per-tier allowance, so it auto-adjusts as long as
`TIER_CREDITS` (from plan-limits.json) is in sync.
