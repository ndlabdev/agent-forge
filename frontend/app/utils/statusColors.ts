import type { RunStatus } from '~/types/run'
import type { BadgeColor } from '~/types/ui'

export function getStatusIndicator(status: RunStatus): { color: string, ring: string } {
  switch (status) {
    case 'success': return { color: 'bg-green-500', ring: 'ring-green-500/20' }
    case 'error': return { color: 'bg-red-500', ring: 'ring-red-500/20' }
    case 'running': return { color: 'bg-blue-500', ring: 'ring-blue-500/20' }
    case 'timeout': return { color: 'bg-amber-500', ring: 'ring-amber-500/20' }
    default: return { color: 'bg-gray-400', ring: 'ring-gray-400/20' }
  }
}

export function getSuccessRateColor(rate: number): string {
  if (rate >= 80) return 'text-emerald-600 dark:text-emerald-400'
  if (rate >= 50) return 'text-amber-600 dark:text-amber-400'
  return 'text-muted'
}

export function getSuccessRateBg(rate: number): string {
  if (rate >= 80) return 'bg-emerald-500'
  if (rate >= 50) return 'bg-amber-500'
  return 'bg-red-500'
}

export function getModelColor(model: string): BadgeColor {
  switch (model) {
    case 'claude-opus-4-6': return 'warning'
    case 'claude-sonnet-4-6': return 'primary'
    case 'claude-haiku-4-5-20251001': return 'success'
    default: return 'neutral'
  }
}
