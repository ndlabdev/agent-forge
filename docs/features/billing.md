# Plan & credits (billing)

Settings › Plan & credits: your credits and plan, or those of the
organization you work in. Money moves only in Stripe, and credits are added
only when Stripe confirms a payment. The plan and the decisions behind it are
in [`docs/BILLING_PLAN.md`](../BILLING_PLAN.md).

## The page (`pages/settings/billing.vue`)

It follows **Showing**:
- **Personal:** your own credits and plan.
- **An organization:** its credits and plan. Its owner manages them. Anyone
  else sees the balance and the plan; admins see everyone's spending, members
  only their own.

From top to bottom:

1. **Credits.**
   - The balance, the average spent a day over 30 days, and how long the
     balance lasts at that pace ("about 11 weeks (to Jan 13)").
   - Spent in 7 and 30 days, and the next credits ("1,200 on Nov 12", or none
     planned).
   - Your low-credit alert (Settings › Usage alerts), the one threshold for
     "running low".
   - **Buy credits** opens the packs, for whichever space the page shows.
2. **The plan.**
   - Its name and where it comes from:
     - **Active**, **Trial**, **Payment failed** or **Ends Nov 12** (a Stripe
       subscription);
     - **Given by Heedpilot** (a paid tier with no subscription, which adds no
       monthly credits);
     - Free.
   - **Change plan / Choose a plan** opens the plans:
     - a subscriber switches or cancels in Stripe's portal, opened at that
       step;
     - anyone else starts a plan through Stripe's checkout.
   - **Payment failed** shows **Update the card**, which opens the portal at
     the card. Cancelled plans show **Keep the plan**.
   - **Manage billing** opens Stripe's portal: invoices, receipts, the card.
3. **Where credits went:** the last 30 days by agent (the top five, the
   others summed), plus charges without an agent (evals, optimizations,
   images in chat). It links to Analytics, or to Organization usage for an
   organization.
4. **Credit activity:** a day at a time, in your time zone.
   - A day's spending is one line: charges, and how many failed runs were
     given back.
   - Each credit added is its own line: a pack bought, a plan's month, an
     admin's adjustment.
   - Each day shows the balance at its end.
5. **How credits work:** what a run of each model costs, and answers that
   match the code:
   - credits never expire;
   - a plan's monthly credits are added and roll over;
   - a failed run is given back.

**When payments aren't set up** (no Stripe key: a dev or self-hosted server),
the page says so and offers no buying. Credits and plans an admin gives still
work.

**Back from Stripe:**
- **A pack** (`?checkout=success&session_id=…`): the page asks
  `GET /billing/checkout/{session}` every 2 seconds, for up to 2 minutes, and
  says in turn:
  - "Paid: adding the credits…";
  - "500 credits added · the balance is now 1,018";
  - "Your bank is still clearing the payment" (it stops asking then);
  - "The payment didn't go through".
- **A plan:** it refreshes until the plan shows as billing.
- The query string is cleared each time, so a reload repeats nothing.

## How it works

**Stripe API versions (`api/v1/billing.py`).** The library uses API
2026-02-25. Since 2025-03-31, Stripe has moved:
- an invoice's subscription to `parent.subscription_details`;
- a line's price to `pricing.price_details`;
- a subscription's period end to its items.

A webhook endpoint sends the shape of its own API version, so
`_invoice_subscription_id`, `_line_price_id` and `_period_end` read both.
Before this, the current shape granted **no monthly credits**, and
`GET /billing/subscription` raised (BL0, 7c788b6).

**Credits added:**
- A pack (`checkout.session.completed` when paid, or
  `checkout.session.async_payment_succeeded` when a bank debit clears).
- A plan's month (`invoice.paid` with `subscription_create` or
  `subscription_cycle`; a mid-period plan change is not granted credits).
- An admin's adjustment.

Each grant is idempotent through `credit_transactions.reference_id`, which is
unique (the session or invoice id).

**One subscription at a time.** A second checkout is refused while one is
active, trialing, past due or unpaid.

**A pack** is bought as your (or the organization's) Stripe customer, with an
invoice, so its receipt is in Manage billing.

**Manage billing** (`POST /billing/portal`, `/billing/org/portal`,
`{flow}`) opens at a step:
- `change_plan` → `subscription_update`;
- `cancel` → `subscription_cancel`;
- `payment_method` → `payment_method_update`.

Any customer can open it, past due included. If Stripe's portal settings
don't allow a step, it opens at the start page and the app says so.

**Stripe failing** returns a 502: "nothing was charged; try again". The reason
is logged.

**The ledger (`core/billing_view.py`)** follows `core/org_usage`'s rule, the
one Analytics and the Dashboard use:
- deduction, usage and a held reservation are spent;
- a refund with a negative amount is a reservation given back (nothing spent);
- a refund with a positive amount gives credits back.

Your ledger has none of an organization's rows, and neither does
`GET /billing/transactions` any more.

## API (signed in)

| Method | Path | What |
|---|---|---|
| GET | `/billing/summary` | The page's numbers for the space you work in |
| GET | `/billing/activity` | `tz`, `before` (a day), `days` (≤ 60) |
| GET | `/billing/checkout/{session_id}` | `credited` / `pending` / `processing` / `unpaid`. The buyer's only; 90 a minute |
| POST | `/billing/checkout`, `/billing/org/checkout` | A pack (`{pack}`) |
| POST | `/billing/subscribe`, `/billing/org/subscribe` | A plan (`{plan}`) |
| POST | `/billing/portal`, `/billing/org/portal` | Manage billing (`{flow?}`) |
| GET | `/billing/subscription`, `/billing/transactions` | As before (the API) |
| POST | `/billing/webhook` | Stripe's events |

## To set up in Stripe

- **Webhook events:**
  - `checkout.session.completed`;
  - `checkout.session.async_payment_succeeded`;
  - `customer.subscription.created`, `.updated` and `.deleted`;
  - `invoice.paid`;
  - `invoice.payment_failed`.
- **Customer portal:** allow plan changes between the Pro and Business prices,
  cancellation and payment method updates. Without them, Change plan and
  Cancel open the portal's start page.
- **Environment:** `STRIPE_PRO_PRICE_ID` and `STRIPE_BUSINESS_PRICE_ID` for
  plans; `STRIPE_SECRET_KEY` and `STRIPE_WEBHOOK_SECRET`.

## Tests

- **`tests/test_billing_webhook.py`**, both Stripe shapes, built from the
  library's own objects:
  - packs: once only; unpaid first, then credited when the debit clears;
  - plan months: idempotent; the plan read from the line's price; no grant
    for a plan change or a non-subscription invoice;
  - period ends; the second-checkout guard; tiers by status.
- **`tests/test_billing_page_pg.py`:**
  - the summary for personal, paying (renewing, cancelling, past due) and an
    organization (owner and member);
  - the activity: given back, credits added, the end-of-day balance, paging;
  - a purchase's outcome: the buyer's only, each state;
  - Manage billing's steps and its fallback;
  - a pack's checkout (customer, invoice, the session in the return URL) and
    Stripe failing;
  - the transactions API is yours only.
- Mutations of the money and permission guards were caught.
- **E2E on the demo account, in the browser:**
  - the page with payments off;
  - the plans and How credits work dialogs;
  - back from a purchase (the webhook's row simulated, then removed);
  - an unknown purchase;
  - the organization's view through Showing;
  - 390 px and dark.
- The paying, failed, cancelling and low-credit states were rendered with a
  stubbed summary.
- Axe is clean everywhere.

## Not yet

- The webhook endpoint's API version, the portal's settings and a live
  payment need checking in Stripe's dashboard: there is no Stripe key in dev.
- A refund rule for subscriptions: the old FAQ promised one that isn't
  confirmed, so it's gone.
