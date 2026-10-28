/** Settings › Plan & credits (docs/BILLING_PLAN.md S3–S6). */

export interface CheckoutResponse {
  status: string
  data: { url: string }
}

export type PortalFlow = 'change_plan' | 'cancel' | 'payment_method'

export interface PortalResponse {
  status: string
  /** flow: the step it opens at; flow_unavailable: asked for one, Stripe's portal settings don't allow it. */
  data: { url: string, flow: PortalFlow | null, flow_unavailable: boolean }
}

export interface BillingPlan {
  tier: 'free' | 'pro' | 'business'
  /** stripe: paid and billing · granted: a paid tier given by Heedpilot · free */
  source: 'stripe' | 'granted' | 'free'
  /** Stripe's: active, trialing, past_due, unpaid… (stripe only) */
  status: string | null
  renews_at: string | null
  /** Set when it is cancelling: the day it ends. */
  ends_at: string | null
  monthly_credits: number | null
  next_credits_at: string | null
}

export interface BillingSpending {
  last_7_days: number
  last_30_days: number
  per_day: number
  /** How many days the balance lasts at that pace; null when nothing was spent. */
  lasts_days: number | null
  by_agent: { agent_id: string, name: string | null, credits: number }[]
  other_agents: number
  /** Charges without a run: evals, optimizations, images in chat. */
  without_agent: number
}

export interface BillingSummary {
  space: 'personal' | 'org'
  org: { id: string, name: string, role: string } | null
  /** Buy credits and change the plan: you, or an organization's owner. */
  can_manage: boolean
  /** An organization's spending: everyone's (owner, admin) or yours in it. */
  spending_scope: 'everyone' | 'yours'
  payments_enabled: boolean
  plans_enabled: boolean
  has_billing_account: boolean
  balance: number
  plan: BillingPlan
  low_credit_threshold: number | null
  spending: BillingSpending
  packs: { key: string, credits: number, price_cents: number }[]
}

export interface CreditAdded {
  id: string
  type: 'topup' | 'subscription' | 'adjustment'
  amount: number
  description: string | null
  balance_after: number
  created_at: string
}

export interface CreditDay {
  day: string
  spent: number
  charges: number
  given_back: number
  added: CreditAdded[]
  balance_after: number | null
}

export interface CreditActivityResponse {
  status: string
  data: { days: CreditDay[], next_before: string | null }
}

export interface CheckoutOutcome {
  state: 'credited' | 'pending' | 'processing' | 'unpaid'
  credits: number | null
  balance: number | null
  org_id: string | null
}
