import type { RunStatus } from '~/types/run'
import type { BadgeColor } from '~/types/ui'

export function getStatusIndicator(status: RunStatus): { color: string, ring: string } {
  switch (status) {
    case 'success': return { color: 'bg-green-500', ring: 'ring-green-500/20' }
    case 'error': return { color: 'bg-red-500', ring: 'ring-red-500/20' }
    case 'running': return { color: 'bg-blue-500', ring: 'ring-blue-500/20' }
    case 'waiting_approval': return { color: 'bg-orange-500', ring: 'ring-orange-500/20' }
    case 'timeout': return { color: 'bg-amber-500', ring: 'ring-amber-500/20' }
    default: return { color: 'bg-gray-400', ring: 'ring-gray-400/20' }
  }
}

// Text colours that read at small sizes (AA): the 700 / 300 shades.
export function getSuccessRateColor(rate: number): string {
  if (rate >= 80) return 'text-emerald-700 dark:text-emerald-300'
  if (rate >= 50) return 'text-amber-700 dark:text-amber-300'
  return 'text-toned'
}

export function getSuccessRateBg(rate: number): string {
  if (rate >= 80) return 'bg-emerald-500'
  if (rate >= 50) return 'bg-amber-500'
  return 'bg-red-500'
}

export function getModelColor(model: string): BadgeColor {
  // Match Anthropic family by prefix so future model bumps (e.g. opus-4-8)
  // keep the same colour without code changes. Historical runs still
  // display correctly because we don't strip deprecated rows.
  if (model.startsWith('claude-opus')) return 'warning'
  if (model.startsWith('claude-sonnet')) return 'primary'
  if (model.startsWith('claude-haiku')) return 'success'
  if (model.startsWith('gpt-5') || model.startsWith('gpt-4')) return 'info'
  if (model.startsWith('gemini')) return 'secondary'
  return 'neutral'
}
