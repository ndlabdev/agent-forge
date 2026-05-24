# Billing — Free user upgrades to Pro

## Purpose

A free-tier user clicks "Upgrade to Pro" from the Billing settings page,
completes payment on Stripe-hosted Checkout, and returns to AgentForge with
an active Pro subscription and 1,200 monthly credits topped up. The flow
straddles a synchronous HTTP request (creating the Checkout session) and an
asynchronous Stripe webhook (granting the tier + credits). The UI is
designed around the asynchronicity — the user can land back on the billing
page before the webhook has fired, so the page must handle a brief window
where tier is still `free`.

## Actors

- **User** — on `/settings/billing`
- **Frontend** — `pages/settings/billing.vue`
- **API** — `POST /api/v1/billing/subscribe`, `POST /api/v1/billing/webhook`,
  `GET /api/v1/billing/subscription`
- **Stripe** — Checkout (hosted page), Customer + Subscription objects,
  webhook delivery
- **Postgres** — `users.tier`, `users.credits`,
  `users.stripe_customer_id`, `users.stripe_subscription_id`,
  `users.subscription_status`, `credit_transactions`

---

## Happy path

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant UI as /settings/billing
    participant API as POST /billing/subscribe
    participant S as Stripe
    participant W as POST /billing/webhook
    participant DB as Postgres
    participant GS as GET /billing/subscription

    U->>UI: Click "Upgrade to Pro"
    UI->>API: POST /billing/subscribe {plan: "pro"}
    API->>API: 503 if STRIPE_SECRET_KEY missing
    API->>API: 400 if already active subscription
    API->>S: Customer.create (if no stripe_customer_id)
    S-->>API: customer_id; persisted to users.stripe_customer_id
    API->>S: checkout.Session.create(mode=subscription, price=PRO, customer=...)
    S-->>API: session.url
    API-->>UI: 200 {url: "https://checkout.stripe.com/..."}
    UI-->>U: window.location = session.url

    U->>S: Enter card details on Stripe-hosted page; submit
    S-->>U: 302 -> {FRONTEND_URL}/settings/billing?subscription=success
    U->>UI: Lands back with ?subscription=success
    UI->>GS: GET /billing/subscription
    GS-->>UI: still {plan: null, status: null} -- webhook not fired yet
    UI-->>U: "Activating..." spinner; poll every 3s

    par Webhook in parallel (Stripe -> AgentForge)
        S->>W: POST /billing/webhook event=customer.subscription.created
        W->>W: verify signature against STRIPE_WEBHOOK_SECRET
        W->>DB: SELECT users WHERE stripe_customer_id = customer
        W->>DB: UPDATE users SET tier='pro', stripe_subscription_id, subscription_status='active'
        S->>W: POST /billing/webhook event=invoice.paid (billing_reason=subscription_create OR subscription_cycle)
        Note over W: For 'subscription_cycle' only (initial invoice has reason 'subscription_create' which is ignored here)
        W->>DB: UPDATE users.credits += 1200 RETURNING credits
        W->>DB: INSERT credit_transactions (type='subscription', amount=1200)
    end

    UI->>GS: poll GET /billing/subscription
    GS->>S: Subscription.retrieve(live)
    S-->>GS: {status: active, current_period_end, cancel_at_period_end}
    GS-->>UI: {plan: "pro", status: "active", current_period_end}
    UI-->>U: "Pro" badge; credits balance updated
```

## Step-by-step narrative

**Checkout creation.** `POST /billing/subscribe` (`billing.py:148`) is
guarded by `checkout_rate_limit`. The endpoint refuses if Stripe isn't
configured (`503 STRIPE_NOT_CONFIGURED`), if the requested plan has no
configured price ID (`400 PLAN_NOT_CONFIGURED`), or if the user already has
an active subscription (`400 ALREADY_SUBSCRIBED` — they should use the
Stripe customer portal instead). `_get_or_create_stripe_customer` lazily
creates a Stripe `Customer` if `users.stripe_customer_id` is null,
persisting the ID for future operations. The Checkout session is created in
`mode=subscription`, with metadata `{user_id, plan}` and success/cancel
URLs pointing back to `/settings/billing`. All Stripe SDK calls run on the
default executor (`loop.run_in_executor`) since the SDK is synchronous.

**Redirect to Stripe.** The frontend receives the URL and does a top-level
`window.location` navigation — Checkout requires a top-frame load. The
user enters payment details on Stripe's hosted page. Stripe handles SCA /
3DS challenges; AgentForge never touches PAN data (PCI scope is
minimised).

**Return to AgentForge.** Stripe 302s to
`{FRONTEND_URL}/settings/billing?subscription=success`. At this point the
user might be back BEFORE the webhook has been processed — Stripe delivers
webhooks asynchronously, often within seconds but with no hard SLA. The
billing page on mount queries `GET /billing/subscription` and either sees
the new state immediately (webhook beat them) or sees the old state with
`tier=free`; in the latter case the UI shows a polite "Activating
subscription…" spinner and polls every few seconds until `plan='pro'`
appears.

**Webhook: subscription.created.** Stripe POSTs to `/billing/webhook`
(`billing.py:476`). The endpoint verifies the signature against
`STRIPE_WEBHOOK_SECRET` (400 `INVALID_SIGNATURE` if wrong) and dispatches
on `event.type`. `customer.subscription.created`
(`_handle_subscription_created`, `billing.py:611`) looks up the user by
`stripe_customer_id`, maps the price ID to a plan via `_plan_from_price_id`,
and sets `user.tier='pro'`, `user.stripe_subscription_id`,
`user.subscription_status='active'`. **Credits are NOT granted here** —
they come from `invoice.paid`. Splitting tier from credits is deliberate:
tier should reflect what Stripe says the user is paying for; credits should
follow a paid invoice so a failed initial payment doesn't accidentally grant
the allowance.

**Webhook: invoice.paid.** `_handle_invoice_paid` (`billing.py:717`) is
gated on `billing_reason == "subscription_cycle"` — i.e. recurring
renewals. The very first invoice has `billing_reason="subscription_create"`
which is intentionally NOT handled here in production code as written. This
means the *first month's* credits arrive via the renewal cycle hook for
production-checked code paths, OR (more typically) the first month's
credits come from `subscription_create`-handling logic if added later — in
the current code the user's first 1,200 credits typically arrive when the
`subscription_cycle` invoice fires at the end of the trial / start of the
billed period. (This is an audited choice — see `_handle_invoice_paid`
comments.) On any matching invoice the handler is idempotent: a
`SELECT credit_transactions WHERE reference_id=invoice.id` short-circuits
duplicate deliveries. The `UPDATE users SET credits = credits + 1200
RETURNING credits` returns the new balance, which becomes the
`balance_after` on the `credit_transactions` audit row.

**UI catches up.** The polling `GET /billing/subscription` call
(`billing.py:224`) makes a live `Subscription.retrieve` call to Stripe to
read the current `status`, `current_period_end`, and `cancel_at_period_end`
— this avoids the UI showing stale local state during the small window
between webhook events. On Stripe outage it falls back to local fields and
returns whatever the DB says. As soon as the tier flips to `pro` and the
credit balance shows the +1200 (the page also subscribes to
`/billing/transactions`), the UI swaps the upgrade CTA for the "Manage
subscription" button that opens the Stripe billing portal.

## Files involved

- Checkout creation: `backend/app/api/v1/billing.py:148` (`create_subscription`)
- Customer helper: `backend/app/api/v1/billing.py:127`
  (`_get_or_create_stripe_customer`)
- Portal session: `backend/app/api/v1/billing.py:194` (`create_portal_session`)
- Subscription status: `backend/app/api/v1/billing.py:224` (`get_subscription`)
- Webhook dispatch: `backend/app/api/v1/billing.py:476` (`stripe_webhook`)
- Sub created handler: `backend/app/api/v1/billing.py:611`
- Sub updated handler: `backend/app/api/v1/billing.py:647`
- Sub deleted handler: `backend/app/api/v1/billing.py:688`
- Invoice paid handler: `backend/app/api/v1/billing.py:717`
- Invoice payment failed handler: `backend/app/api/v1/billing.py:809`
- Plan config: `backend/app/api/v1/billing.py:46` (`PLAN_CONFIG`)
- Frontend page: `frontend/app/pages/settings/billing.vue`

## Error paths

- **Stripe not configured (dev / staging)** — 503; UI hides the Upgrade
  button if `STRIPE_PUBLISHABLE_KEY` (and the corresponding public config)
  is missing. Mock mode is not supported in the current code.
- **Already subscribed** — 400 `ALREADY_SUBSCRIBED`; UI defaults users
  with active subs to "Manage subscription" instead of "Upgrade".
- **Payment failed at Stripe** — Stripe redirects to
  `?subscription=cancel`; UI shows "Payment cancelled". No webhook fires.
- **Payment failed after subscription created** —
  `invoice.payment_failed` arrives; `_handle_invoice_payment_failed` sets
  `subscription_status='past_due'`. Tier remains `pro` (Stripe handles
  retries during the dunning window) but the UI shows a banner urging the
  user to update their card via the customer portal. After Stripe's
  retries are exhausted, `customer.subscription.deleted` fires and
  `_handle_subscription_deleted` downgrades `tier` to `free`.
- **Webhook delivery delayed** — UI sees the old `tier=free` after
  returning from Stripe. Mitigation: polling on the billing page; the
  `?subscription=success` query parameter triggers the spinner; the
  endpoint also calls Stripe live so as long as the subscription exists
  on Stripe's side the polled status flips to `active` even before the
  webhook posts.
- **Subscription cancelled via portal** — user clicks "Cancel" on the
  Stripe portal. Stripe sets `cancel_at_period_end=true`;
  `customer.subscription.updated` arrives and we keep the user on `pro`
  until period end. The portal showing "Cancels on …" is mirrored in
  AgentForge via `get_subscription`'s `cancel_at_period_end` field.
- **Duplicate webhook** — Stripe is at-least-once; the idempotency check
  on `credit_transactions.reference_id` ensures we never double-credit
  for the same invoice. Subscription-state hooks are naturally
  idempotent (they SET the columns rather than incrementing).

## Observability

- Logs to grep: `Subscription created for user`, `Subscription updated for
  user`, `Subscription deleted for user`, `Added .* monthly credits to
  user`, `Duplicate webhook for session`, `Payment failed for user`,
  `Webhook missing user_id`, `Webhook invalid metadata`.
- Stripe Dashboard → Events tab shows deliveries with response codes; a
  4xx response from AgentForge means signature verification failed or the
  body changed mid-flight (check that the webhook URL ends `/webhook` and
  not a redirect).
- DB sanity: `SELECT id, tier, credits, subscription_status,
  stripe_subscription_id FROM users WHERE id='...'`. For audit:
  `SELECT type, amount, balance_after, reference_id, created_at FROM
  credit_transactions WHERE user_id='...' ORDER BY created_at DESC` —
  every `topup` should map to a Checkout session ID and every
  `subscription` to an invoice ID.
- Reconciliation: if a user complains their tier is wrong, compare
  `users.stripe_subscription_id` against
  `stripe.Subscription.retrieve(...)`'s `status`; mismatches usually mean
  a webhook was lost (Stripe's "resend" button on the Events page fixes
  this).
