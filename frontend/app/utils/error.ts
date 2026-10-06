interface ApiError {
  data?: {
    detail?: string | {
      code?: string
      message?: string
      error?: { message?: string }
    }
    /** Request validation errors (422): the first field's reason is the useful part. */
    error?: { message?: string, details?: { loc?: (string | number)[], msg?: string }[] }
  }
  message?: string
}

function validationMessage(e: ApiError): string | undefined {
  const msg = e?.data?.error?.details?.[0]?.msg
  return msg ? msg.replace(/^Value error, /, '') : undefined
}

export function getErrorMessage(err: unknown, fallback = 'Something went wrong.'): string {
  const e = err as ApiError
  const detail = e?.data?.detail
  if (typeof detail === 'string') return detail
  return detail?.message
    ?? detail?.error?.message
    ?? validationMessage(e)
    ?? e?.data?.error?.message
    ?? e?.message
    ?? fallback
}

/** Extract a structured error code (e.g. "IMAGE_LIMIT_EXCEEDED") if the API returns one. */
export function getErrorCode(err: unknown): string | undefined {
  const e = err as ApiError
  const detail = e?.data?.detail
  return typeof detail === 'object' ? detail?.code : undefined
}

export const ERROR_CATEGORIES: Record<string, { label: string, icon: string }> = {
  timeout: { label: 'Timeout', icon: 'i-lucide-clock' },
  budget_exceeded: { label: 'Budget Exceeded', icon: 'i-lucide-wallet' },
  step_limit: { label: 'Step Limit', icon: 'i-lucide-list-ordered' },
  rate_limit: { label: 'Rate Limited', icon: 'i-lucide-gauge' },
  tool_error: { label: 'Tool Error', icon: 'i-lucide-wrench' },
  other: { label: 'Error', icon: 'i-lucide-x-circle' }
}

export function classifyError(msg: string): string {
  const lower = msg.toLowerCase()
  if (lower.includes('timeout') || lower.includes('timed out')) return 'timeout'
  if (lower.includes('budget limit') || lower.includes('insufficient credits')) return 'budget_exceeded'
  if (lower.includes('max steps') || lower.includes('max_tool_calls')) return 'step_limit'
  if (lower.includes('rate limit') || lower.includes('429')) return 'rate_limit'
  if (lower.includes('unknown tool') || lower.includes('tool execution')) return 'tool_error'
  return 'other'
}
