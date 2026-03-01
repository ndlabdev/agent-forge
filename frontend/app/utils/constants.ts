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
  { label: 'Haiku 4.5', value: 'claude-haiku-4-5-20251001' },
  { label: 'Sonnet 4.6', value: 'claude-sonnet-4-6' },
  { label: 'Opus 4.6', value: 'claude-opus-4-6' }
]

export const TOOL_FILTER_OPTIONS = [
  { label: 'Web Search', value: 'web_search' },
  { label: 'Web Scrape', value: 'web_scrape' },
  { label: 'HTTP Request', value: 'http_request' },
  { label: 'Email Send', value: 'email_send' },
  { label: 'File Create', value: 'file_create' }
]

export const AVAILABLE_TOOLS = [
  { value: 'web_search', label: 'Web Search', description: 'Search the internet' },
  { value: 'web_scrape', label: 'Web Scrape', description: 'Extract content from URLs' },
  { value: 'http_request', label: 'HTTP Request', description: 'Call external APIs' },
  { value: 'email_send', label: 'Email Send', description: 'Send emails via Resend' },
  { value: 'file_create', label: 'File Create', description: 'Create text/CSV/markdown files' }
]
