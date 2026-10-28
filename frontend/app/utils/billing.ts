import type { BillingPlan } from '~/types/billing'

/** "Nov 12" — a day the page names (a renewal, when credits run out). */
export function billingDay(iso: string): string {
  return new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
}

/** How long a balance lasts, as people say it: "about 11 weeks (to Jan 13)". */
export function lastsFor(days: number | null): string | null {
  if (days == null) return null
  if (days > 365) return 'more than a year'
  const until = billingDay(new Date(Date.now() + days * 86_400_000).toISOString())
  if (days < 1) return 'less than a day'
  if (days < 14) return `about ${days} day${days === 1 ? '' : 's'} (to ${until})`
  return `about ${Math.round(days / 7)} weeks (to ${until})`
}

/** A plan's state in a word or two, and whether it needs you. */
export function planState(plan: BillingPlan): { label: string, tone: 'success' | 'warning' | 'neutral' } | null {
  if (plan.source === 'granted') return { label: 'Given by Heedpilot', tone: 'neutral' }
  if (plan.source !== 'stripe') return null
  if (plan.ends_at) return { label: `Ends ${billingDay(plan.ends_at)}`, tone: 'warning' }
  if (plan.status === 'past_due' || plan.status === 'unpaid') return { label: 'Payment failed', tone: 'warning' }
  if (plan.status === 'trialing') return { label: 'Trial', tone: 'success' }
  return { label: 'Active', tone: 'success' }
}

export function dollars(cents: number): string {
  return `$${(cents / 100).toLocaleString('en-US', { minimumFractionDigits: cents % 100 ? 2 : 0 })}`
}

/** Go to Stripe (checkout, Manage billing). */
export function goToStripe(url: string | undefined): void {
  if (url) window.location.href = url
}
