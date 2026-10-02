# Billing — Credits & Stripe

## 1. Purpose

AgentForge meters every agent run through an internal **credit** unit and
monetises usage through Stripe in two ways:

1. A recurring **subscription** that sets the user's tier (Pro or Business)
   and refills a monthly credit allowance.
2. One-time **credit packs** that top-up the balance without changing the
   tier.

Credits (not dollars-per-token) keep pricing predictable for users and give
operators a single lever to absorb provider price swings — change the
`credit_cost` of a model row and every downstream allowance re-balances.

Source files: `backend/app/api/v1/billing.py`,
`backend/app/workers/tasks.py`, `backend/app/models/credit_transaction.py`,
`backend/app/models/user.py`, `backend/app/models/organization.py`,
`frontend/app/utils/constants.ts`, `frontend/app/components/billing/*.vue`.

## 2. Credit system

Every run debits the user (or the owning org) a fixed number of credits
driven by the chosen model. The cost is read from the `ai_models` catalog at
run start (`get_credit_cost` in `app/core/llm_router.py`) and denormalised
onto `runs.credits_used`.

| Tier | Models | Cost / run |
| --- | --- | --- |
| Fastest | Claude Haiku 4.5, GPT-5.4-nano, Gemini 3.5 Flash-Lite | **1 credit** |
| Balanced | Claude Sonnet 5.5, GPT-5.4-mini, Gemini 3.8 Flash | **3 credits** |
| Smartest | Claude Opus 5.5, GPT-5.1 | **5 credits** |

`ModelPricing.vue` derives the band from `credit_cost` itself — there's no
hardcoded model list to drift.

A "run" is one engine invocation regardless of how many internal tool / LLM
iterations the agent performs. Token-level usage is tracked separately on
`runs.total_tokens` / `runs.total_cost` for analytics, but billing is per-run.

## 3. Tiers

Three tiers gate model access, throughput, and power features. Allowances live
in `PLAN_CONFIG` (backend) and `TIER_CREDITS` (frontend), which must stay in
lockstep — both files reference `docs/PRICING.md` for the canonical numbers.

| Capability | Free | Pro ($24/mo) | Business ($59/mo) |
| --- | --- | --- | --- |
| Monthly credits | **150** (one-time signup grant) | **1 200** | **4 000** |
| Concurrent runs | 3 | 10 | 100 |
| Images / run · max size | 1 · 5 MB | 5 · 10 MB | 10 · 20 MB |
| Models | Flash-Lite / Haiku / nano (1-credit tier only) | + Sonnet 5.5, GPT-5.4 Mini, Gemini 3.8 Flash | + Opus 5.5, GPT-5.1 |
| Run rate limit | 10/min | 10/min (priority queue) | 10/min (dedicated workers) |
| Custom HTTP tools, MCP, A/B, batch, widget, monitoring | — | yes | yes |
| Fine-tuning, audit logs, SLA support | — | — | yes |

The Free tier's 150-credit grant is **one-time** — `invoice.paid` never fires
for it, so a spent Free user must buy a pack, upgrade, or wait for an admin
grant. Tier gates are enforced at the model layer (the LLM router refuses
models the tier can't access, falling back to the cheapest allowed model) and
duplicated client-side + server-side for feature visibility and 403/422
responses.

## 4. Credit reservation flow

Reservation is a two-phase protocol so a crashed worker, network blip, or
cancelled task never destroys a credit permanently. Implementation lives in
`tasks.py` `process_run`.

1. **Resolve tier & model** — `effective_tier = org.tier if org else
   user.tier`; `select_model(...)` returns the model id; `get_credit_cost`
   gives the cost.
2. **BYOK short-circuit** — if `user_api_keys` has an active row for the
   model's provider, `user_api_key` is set and reservation is skipped (§5).
3. **Reserve atomically** — `UPDATE … WHERE credits >= :cost RETURNING
   credits` either succeeds (returns new balance) or returns no row
   (insufficient → `INSUFFICIENT_CREDITS`). The `WHERE` predicate is what
   makes this race-safe; we never read-then-write. Org agents debit
   `organizations.credits` (`tasks.py:251`); personal agents debit
   `users.credits` (`tasks.py:278`).
4. **Insert `credit_transactions`** with `type='reservation'`,
   `amount=-credit_cost`, `balance_after=row[0]`, `run_id=run.id`,
   `reference_id=run.id` (`tasks.py:265` / `:292`). The unique
   `idx_credit_transactions_reference` index blocks double-charging on
   retries.
5. **Commit reservation + `RunStatus.RUNNING` together** so an observer never
   sees a deducted balance against a non-existent run (`tasks.py:303-307`).
6. **Execute the engine.** On success (`tasks.py:368-371`) the row is mutated
   in place: `credit_txn.type = "deduction"`. No second balance write — the
   credit is already gone; we're relabeling the ledger entry.
7. **On `TimeoutError` / `Exception`** (`tasks.py:382` / `:394`)
   `_release_credits` increments the balance back by `credit_cost` and
   appends a `type='refund'` row with positive `amount`. The original
   reservation row stays for audit; reservation + refund nets to zero.

A worker that crashes between steps 5 and 6 is caught by a reaper that scans
`runs` rows stuck in `RUNNING` past `timeout_at` and runs the same release
path.

## 5. BYOK exception

If the user supplies a provider key in **Settings → API Keys** (Fernet-encrypted
in `user_api_keys`), the engine bypasses the ledger for matching-provider runs
(`tasks.py:205-223`):

- The reservation block is skipped (`credit_cost` is still computed for
  analytics).
- `run.credits_used = 0` (`tasks.py:339`).
- `user_api_keys.last_used_at` is bumped.
- Monthly budget caps (`UsageAlert.monthly_budget_*`) are not enforced.

BYOK is opt-out per provider: an Anthropic key still leaves OpenAI runs on
credits.

## 6. Stripe checkout — one-time credit packs

`POST /api/v1/billing/checkout` (personal) and `/org/checkout` (org) create a
Stripe Checkout Session in `mode=payment`. Packs (`CREDIT_PACKS` in
`billing.py:36`):

| pack id | credits | price (USD) |
| --- | --- | --- |
| `100`  | 100   | $5.00 |
| `500`  | 500   | $22.00 |
| `1500` | 1 500 | $55.00 |

Session metadata (`user_id` or `org_id`, plus `credits`) is the contract
between checkout and the webhook. The frontend redirects to `session.url`;
the actual grant happens async when Stripe POSTs `checkout.session.completed`.

`_handle_checkout_completed` (billing.py:516) validates the metadata, checks
`reference_id` (Stripe session id) for idempotency, then `UPDATE …
RETURNING credits` on either `users` or `organizations` and writes a
`type='topup'` ledger row.

## 7. Stripe subscription

`POST /api/v1/billing/subscribe` takes `{plan: "pro" | "business"}` and creates
a `mode=subscription` session against `STRIPE_PRO_PRICE_ID` /
`STRIPE_BUSINESS_PRICE_ID`. Users already `active` are blocked (use the portal
to switch) so we never end up with two parallel subscriptions. Stripe
customers are provisioned lazily via `_get_or_create_stripe_customer`. The
`/org/subscribe` flow is identical but stores the customer on
`organizations.stripe_customer_id`.

Subscription state is driven entirely by webhooks; local fields (`tier`,
`subscription_status`, `stripe_subscription_id`) are mirrors:

| Event | Effect |
| --- | --- |
| `customer.subscription.created` | Set `tier`, `stripe_subscription_id`, `subscription_status` from the price id → plan map. Org is matched before user. |
| `customer.subscription.updated` | Refresh `subscription_status` and re-resolve `tier` (handles portal plan switches). |
| `customer.subscription.deleted` | Downgrade to `tier='free'`, clear subscription fields. Unused credits are **kept**. |
| `invoice.paid` (`billing_reason='subscription_cycle'`) | Add `monthly_credits` to balance, write `type='subscription'` row keyed by `invoice.id`. First-invoice (`subscription_create`) is ignored — no double-credit. |
| `invoice.payment_failed` | Set `subscription_status='past_due'`. Tier is unchanged; Stripe retries for ~3 weeks before the `subscription.deleted` downgrade fires. |

The refill model is **additive**, not "reset to allowance" — an
under-utilised month carries credits into the next one, matching the
BalanceCard UI's `current / allowance` display.

## 8. Customer portal

`POST /api/v1/billing/portal` (and `/org/portal`) returns a Stripe-hosted
Billing Portal URL where the user updates their card, switches plans (fires
`subscription.updated`), or cancels (`cancel_at_period_end=true`, then
`subscription.deleted` at period end). Missing `stripe_customer_id` returns
`NO_CUSTOMER` — the UI funnels these users to `/subscribe`. Portal and
checkout endpoints sit behind `checkout_rate_limit` /
`stripe_portal_rate_limit` to prevent session churn.

## 9. Organisation-level billing

Every personal endpoint has a `/org/*` twin guarded by `require_org_owner` —
only the org owner can buy credits, subscribe, or open the portal so the
billing-of-record stays accountable.

Tier resolution rule (`tasks.py:196`):

```python
effective_tier = org.tier if org else user.tier
```

When an agent has `org_id` set, the org's tier overrides the user's tier for
model selection, image limits, and credit pool. A Free user inside a Business
org gets Business privileges on that org's agents without touching their
personal credits; a Pro user's personal agent still bills personal credits
even inside a Free org. Org credits default to `0` (no signup grant) and
`tier='business'` to keep demo orgs usable pre-subscription.

## 10. Transactions log

`credit_transactions` is the append-only ledger covering every credit
movement. Key fields:

| Column | Purpose |
| --- | --- |
| `user_id` | Always set — even org transactions record the acting user. |
| `org_id` | Set only when the credit pool is the org's. |
| `type` | `reservation`, `deduction`, `refund`, `topup`, `subscription`, `admin_grant`. |
| `amount` | Signed integer — debits negative, credits positive. |
| `balance_after` | Post-write balance for fast reconciliation. |
| `run_id` | Links the row to the run that triggered it (nullable for top-ups). |
| `reference_id` | External idempotency key (Stripe session/invoice id, run id). Unique partial index. |

`GET /api/v1/billing/transactions?page&limit` powers the history UI and is
the canonical reconciliation feed for support / finance.

## 11. Sequence — upgrade to Pro

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant FE as Frontend (Plans.vue)
    participant API as POST /billing/subscribe
    participant ST as Stripe
    participant WH as POST /billing/webhook
    participant DB as Postgres

    U->>FE: Click "Upgrade to Pro"
    FE->>API: { plan: "pro" }
    API->>DB: Ensure user.stripe_customer_id (create if missing)
    API->>ST: checkout.Session.create(mode=subscription, price=STRIPE_PRO_PRICE_ID)
    ST-->>API: session.url
    API-->>FE: { url }
    FE->>ST: window.location = url
    U->>ST: Enter card, confirm
    ST-->>U: Redirect → /settings/billing?subscription=success
    ST->>WH: customer.subscription.created
    WH->>DB: user.tier='pro', subscription_status='active', stripe_subscription_id=…
    ST->>WH: invoice.paid (billing_reason=subscription_create)
    Note over WH: ignored — only subscription_cycle refills credits
    Note over ST,WH: 30 days later
    ST->>WH: invoice.paid (billing_reason=subscription_cycle)
    WH->>DB: users.credits += 1200; insert tx (type='subscription')
```

## 12. Sequence — run reservation lifecycle

```mermaid
sequenceDiagram
    autonumber
    participant W as Worker (tasks.process_run)
    participant DB as Postgres
    participant EN as AgentEngine
    participant LLM as Provider API

    W->>DB: SELECT user, agent, org
    W->>W: effective_tier, model, credit_cost
    alt BYOK key for provider
        W->>EN: run(user_api_key=…)
        EN-->>W: result (credits_used=0)
        W->>DB: UPDATE run status=success
    else credit-paid
        W->>DB: UPDATE users SET credits=credits-cost WHERE credits>=cost RETURNING credits
        alt insufficient
            DB-->>W: 0 rows
            W->>DB: UPDATE run status=error (INSUFFICIENT_CREDITS)
        else reserved
            DB-->>W: new_balance
            W->>DB: INSERT credit_transactions (type=reservation, run_id, reference_id=run.id)
            W->>DB: COMMIT (run=RUNNING + reservation)
            W->>EN: run(...)
            EN->>LLM: completions
            alt success
                LLM-->>EN: response
                EN-->>W: result
                W->>DB: UPDATE credit_transactions SET type='deduction'
                W->>DB: UPDATE run status=success, credits_used=cost
            else timeout / error
                EN-->>W: raise
                W->>DB: UPDATE users SET credits=credits+cost
                W->>DB: INSERT credit_transactions (type='refund', amount=+cost)
                W->>DB: UPDATE run status=error/timeout
            end
            W->>DB: COMMIT
        end
    end
```

## 13. Webhook security

The webhook is the highest-value endpoint — a forged event mints credits —
so it has three layers:

1. **Signature verification.** Every request goes through
   `stripe.Webhook.construct_event(payload, sig, STRIPE_WEBHOOK_SECRET)`;
   missing/bad signatures get `400 INVALID_SIGNATURE`. The webhook is exempt
   from JWT auth because the signature *is* the auth.
2. **Idempotency via `reference_id`.** Handlers pre-check
   `credit_transactions.reference_id == event_id` and bail if a row exists.
   The unique partial index `idx_credit_transactions_reference` makes this
   race-safe under concurrent redeliveries.
3. **Defensive validation.** Metadata `credits` is coerced via `int(...)` and
   matched against the `CREDIT_PACKS` whitelist — a tampered
   `credits=99999999` is rejected even if the signature passed.

`STRIPE_WEBHOOK_SECRET` unset returns `503 WEBHOOK_NOT_CONFIGURED` (useful
when Stripe CLI's tunnel isn't running locally).

## 14. API endpoints

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| `POST` | `/api/v1/billing/checkout` | user | Create one-time credit-pack session. |
| `POST` | `/api/v1/billing/subscribe` | user | Start Pro/Business subscription. |
| `POST` | `/api/v1/billing/portal` | user | Stripe customer portal URL. |
| `GET`  | `/api/v1/billing/subscription` | user | Current subscription status (live from Stripe with local fallback). |
| `GET`  | `/api/v1/billing/transactions` | user | Paginated ledger for the current user. |
| `POST` | `/api/v1/billing/org/checkout` | org owner | Buy org credits. |
| `POST` | `/api/v1/billing/org/subscribe` | org owner | Subscribe the org. |
| `POST` | `/api/v1/billing/org/portal` | org owner | Org Stripe portal. |
| `GET`  | `/api/v1/billing/org/subscription` | org owner | Org subscription status. |
| `POST` | `/api/v1/billing/webhook` | Stripe signature | All Stripe events. |

All authenticated endpoints honour the standard JWT cookie/header auth and
return the unified `{status, data, meta?}` envelope (`schemas/responses.py`).

## 15. Operational notes

**Webhook failures.** Stripe retries failed deliveries with exponential
backoff for ~3 days; transient DB outages self-heal. Manual reconciliation
is only needed if the webhook URL was misconfigured for >3 days or a handler
raised on a non-retryable bug. Use Stripe dashboard → Developers → Events
to re-send any event — `reference_id` idempotency makes redelivery safe.

**Stuck `RUNNING` reservations.** If a worker dies between reservation commit
and release, the reaper (`schedule_reap_stuck_runs`) marks runs past
`timeout_at` as `TIMEOUT` and triggers the refund. To investigate manually,
find `credit_transactions` rows with `type='reservation'` whose run is
terminal but without a matching `deduction` or `refund`.

**Pricing changes.** Bumping `PLAN_CONFIG.pro.monthly_credits` affects future
`invoice.paid` cycles only — webhooks read `PLAN_CONFIG` live. To regrant
immediately, insert `type='admin_grant'` rows.

**Local dev.** Leaving `STRIPE_SECRET_KEY` unset makes billing endpoints
return `503 STRIPE_NOT_CONFIGURED`; the credit ledger still works via signup
grants and admin grants — handy for self-hosted deployments.

**Tier mismatch debugging.** "I subscribed but I'm still Free" → check, in
order: the Stripe customer for an active subscription, the user/org
`stripe_customer_id`, the `subscription_status` mirror, and the most recent
`customer.subscription.*` event in the Stripe dashboard. The log line
`Subscription created for user … plan=…` is the authoritative mirror update.
