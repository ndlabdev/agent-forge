import type { CloneMeta } from '~/queries/useMarketplace'

/** What a clone toast says: where it went, what asks first, what was left out
 * (docs/MARKETPLACE_PLAN.md MK0 — a copy starts safe). */
export function cloneNotice(meta: CloneMeta | undefined): string {
  const parts = ['Added to your agents.']
  if (meta?.asks_before.length) parts.push(`It asks you before using: ${meta.asks_before.join(', ')}.`)
  if (meta?.left_out.length) parts.push(`Left out — not available to you: ${meta.left_out.join(', ')}.`)
  return parts.join(' ')
}
