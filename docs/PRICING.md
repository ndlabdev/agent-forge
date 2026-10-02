# Pricing & Credits

> Last revised: 2026-05-12. If you change `PLAN_CONFIG` in
> [backend/app/api/v1/billing.py](../backend/app/api/v1/billing.py) or the
> `User.credits` default in [backend/app/models/user.py](../backend/app/models/user.py),
> update this doc and the comparison table in
> [Plans.vue](../frontend/app/components/billing/Plans.vue) too.

## Plan allowances

| Plan | Price | Credits | $/credit |
|---|---|---|---|
| Free | $0 (one-time signup grant) | 150 | — |
| Pro | $24 / month | 1,200 | $0.020 |
| Business | $59 / month | 4,000 | $0.015 |

## Credit cost per model (DB-driven, `ai_models.credit_cost`)

| Model | Credits / run | Tier required |
|---|---|---|
| Gemini 3.5 Flash-Lite, GPT-5.4 Nano, Claude Haiku 4.5 | 1 | Free |
| Gemini 3.8 Flash, Claude Sonnet 5.5, GPT-5.4 Mini | 3 | Pro+ |
| GPT-5.1, Claude Opus 5.5 | 5 | Pro+ |

## Daily usage envelope (approx.)

| Plan | Flash runs / day | Sonnet runs / day | Opus runs / day |
|---|---|---|---|
| Free (150 total) | 150 total | 50 total | 30 total |
| Pro (1,200 / mo) | 40 | 13 | 8 |
| Business (4,000 / mo) | 133 | 44 | 26 |

## Margin model

Average Sonnet run consumes ~2K input + 500 output tokens. Raw provider cost
at Anthropic list price ($3 in / $15 out per 1M tokens):

```
cost = (2000 × 3 + 500 × 15) / 1_000_000 ≈ $0.014 / run
```

| Plan | Revenue | LLM raw cost @ full Sonnet usage | Gross margin |
|---|---|---|---|
| Pro $24 | $24 | 400 × $0.014 ≈ $5.6 | **77%** |
| Business $59 | $59 | 1,333 × $0.014 ≈ $18.7 | **68%** |

Opus-heavy usage drops margin meaningfully; current ratio keeps cushion.

## Why these numbers (2026-05 revision)

Earlier allowances (Free 100 / Pro 600 / Business 1,800) put Pro at
~$0.12/Sonnet-run — well above the industry psychological threshold where
users start preferring raw API access (~$0.05). The current revision
targets:

- **Pro**: $0.06 / Sonnet run → "premium fine" zone, comparable to Stack AI
  and Bardeen, while keeping 77% gross margin.
- **Business**: $0.045 / Sonnet run → comfortable team-scale daily use.
- **Free**: 150 credits → enough for ~50 Sonnet evaluations before deciding.

Aggressive expansion (Pro 2,000 / Business 6,000) was rejected because:
1. Opus usage shift would push margins to ~50%, risky without brand power.
2. Once set, customer expectation is hard to walk back without backlash.
3. Conversion data after this revision will inform the next bump (or
   add-on packs).

## Credit refunds and re-runs

- Engine refunds reserved credits on **timeout** or **error** status —
  see `_release_credits` in
  [backend/app/workers/tasks.py](../backend/app/workers/tasks.py).
- A **successful** run with an unsatisfying answer keeps the deduction;
  re-running via `POST /runs/{id}/rerun` is treated as a brand-new run and
  costs credits again. Consider this when documenting customer support
  policy.

## Where to change allowances

| What | Where |
|---|---|
| Free signup grant | `User.credits` default + alembic migration |
| Pro/Business monthly | `PLAN_CONFIG` in `billing.py` |
| UI display | `TIER_ALLOWANCE` in `BalanceCard.vue` + Plans.vue cards + comparison table |
| Comparison table runs/day | `compareData` in `Plans.vue` |

All four must move together. The low-balance warning in `BalanceCard.vue`
is computed at 20% of the per-tier allowance, so it auto-adjusts as long as
`TIER_ALLOWANCE` is in sync.
