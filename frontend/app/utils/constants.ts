export const MODEL_OPTIONS = [
  { label: 'Auto (smart router)', value: 'auto' },
  { label: 'Claude Haiku 4.5 (fastest, 1 credit)', value: 'claude-haiku-4-5-20251001' },
  { label: 'Claude Sonnet 4.6 (balanced, 3 credits)', value: 'claude-sonnet-4-6' },
  { label: 'Claude Opus 4.6 (smartest, 15 credits)', value: 'claude-opus-4-6' }
]

export const MODEL_LABELS: Record<string, string> = {
  'auto': 'Auto',
  'claude-haiku-4-5-20251001': 'Haiku 4.5',
  'claude-sonnet-4-6': 'Sonnet 4.6',
  'claude-opus-4-6': 'Opus 4.6'
}

export const MODEL_FILTER_OPTIONS = [
  { label: 'Haiku 4.5', value: 'claude-haiku-4-5-20251001' },
  { label: 'Sonnet 4.6', value: 'claude-sonnet-4-6' },
  { label: 'Opus 4.6', value: 'claude-opus-4-6' }
]

export const DATE_FILTER_OPTIONS = [
  { label: 'Today', value: 'today' },
  { label: 'Last 7 days', value: '7d' },
  { label: 'Last 30 days', value: '30d' }
]

export const AGENT_MODEL_FILTER_OPTIONS = [
  { label: 'Auto', value: 'auto' },
  ...MODEL_FILTER_OPTIONS
]

export const AVAILABLE_TOOLS = [
  { value: 'web_search', label: 'Web Search', description: 'Search the internet' },
  { value: 'web_scrape', label: 'Web Scrape', description: 'Extract content from URLs' },
  { value: 'http_request', label: 'HTTP Request', description: 'Call external APIs' },
  { value: 'email_send', label: 'Email Send', description: 'Send emails via Resend' },
  { value: 'file_create', label: 'File Create', description: 'Create text/CSV/markdown files' }
]

export const TOOL_FILTER_OPTIONS = AVAILABLE_TOOLS.map(({ value, label }) => ({ label, value }))

// ── Schedule ─────────────────────────────────────────────────

export const CRON_PRESETS = [
  { label: 'Every hour', value: '0 * * * *' },
  { label: 'Every day at 9:00 AM', value: '0 9 * * *' },
  { label: 'Every day at 6:00 PM', value: '0 18 * * *' },
  { label: 'Every Monday at 9:00 AM', value: '0 9 * * 1' },
  { label: 'Custom', value: 'custom' },
]

export const CRON_LABELS: Record<string, string> = {
  '0 * * * *': 'Every hour',
  '0 9 * * *': 'Every day at 9:00 AM',
  '0 18 * * *': 'Every day at 6:00 PM',
  '0 9 * * 1': 'Every Monday at 9:00 AM',
}

// ── Notifications ────────────────────────────────────────────

export const NOTIFICATION_EVENT_LABELS: Record<string, string> = {
  success: 'Completed',
  error: 'Failed',
  timeout: 'Timed out',
}

export const NOTIFICATION_EVENT_COLORS: Record<string, string> = {
  success: 'success',
  error: 'error',
  timeout: 'warning',
}

export const TIMEZONE_OPTIONS = [
  { label: 'UTC', value: 'UTC' },
  { label: 'US/Eastern', value: 'US/Eastern' },
  { label: 'US/Pacific', value: 'US/Pacific' },
  { label: 'Europe/London', value: 'Europe/London' },
  { label: 'Europe/Paris', value: 'Europe/Paris' },
  { label: 'Asia/Tokyo', value: 'Asia/Tokyo' },
  { label: 'Asia/Ho_Chi_Minh', value: 'Asia/Ho_Chi_Minh' },
  { label: 'Asia/Shanghai', value: 'Asia/Shanghai' },
  { label: 'Australia/Sydney', value: 'Australia/Sydney' },
]
