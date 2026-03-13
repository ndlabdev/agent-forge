import type { BadgeColor } from '~/types/ui'

export const DATE_FILTER_OPTIONS = [
  { label: 'Today', value: 'today' },
  { label: 'Last 7 days', value: '7d' },
  { label: 'Last 30 days', value: '30d' }
]

export const AVAILABLE_TOOLS = [
  // Web & API
  { value: 'web_search', label: 'Web Search', description: 'Search the internet' },
  { value: 'web_scrape', label: 'Web Scrape', description: 'Extract content from URLs' },
  { value: 'http_request', label: 'HTTP Request', description: 'Call external APIs' },
  // Code & Data
  { value: 'code_execute', label: 'Code Execute', description: 'Run Python or JavaScript code in sandbox' },
  { value: 'database_query', label: 'Database Query', description: 'Execute read-only SQL queries' },
  { value: 'json_transform', label: 'JSON Transform', description: 'Extract, filter & transform JSON data' },
  { value: 'calculator', label: 'Calculator', description: 'Evaluate math expressions safely' },
  { value: 'regex_tool', label: 'Regex', description: 'Pattern matching & text replacement' },
  // Files & Media
  { value: 'file_create', label: 'File Create', description: 'Create text/CSV/markdown files' },
  { value: 'pdf_read', label: 'PDF Read', description: 'Extract text content from PDF files' },
  { value: 'image_generate', label: 'Image Generate', description: 'Generate images with DALL-E 3' },
  { value: 'text_to_speech', label: 'Text to Speech', description: 'Convert text to audio with OpenAI TTS' },
  // Integrations
  { value: 'email_send', label: 'Email Send', description: 'Send emails via Resend' },
  { value: 'slack_notify', label: 'Slack Notify', description: 'Send messages to Slack channels' },
  { value: 'github', label: 'GitHub', description: 'Interact with GitHub repos, issues & PRs' },
  { value: 'google_sheets', label: 'Google Sheets', description: 'Read & write Google Spreadsheets' },
  { value: 's3_upload', label: 'S3 Upload', description: 'Upload files to S3-compatible storage' }
]

export const TOOL_FILTER_OPTIONS = AVAILABLE_TOOLS.map(({ value, label }) => ({ label, value }))

// ── Provider ────────────────────────────────────────────────

export const PROVIDER_OPTIONS = [
  { label: 'Anthropic', value: 'anthropic' },
  { label: 'OpenAI', value: 'openai' },
  { label: 'Google', value: 'google' }
]

export const PROVIDER_LABELS: Record<string, string> = {
  anthropic: 'Anthropic',
  openai: 'OpenAI',
  google: 'Google'
}

export const PROVIDER_KEY_PLACEHOLDERS: Record<string, string> = {
  anthropic: 'sk-ant-api03-...',
  openai: 'sk-...',
  google: 'AI...'
}

// ── Schedule ─────────────────────────────────────────────────

export const CRON_PRESETS = [
  { label: 'Every hour', value: '0 * * * *' },
  { label: 'Every day at 9:00 AM', value: '0 9 * * *' },
  { label: 'Every day at 6:00 PM', value: '0 18 * * *' },
  { label: 'Every Monday at 9:00 AM', value: '0 9 * * 1' },
  { label: 'Custom', value: 'custom' }
]

export const CRON_LABELS: Record<string, string> = {
  '0 * * * *': 'Every hour',
  '0 9 * * *': 'Every day at 9:00 AM',
  '0 18 * * *': 'Every day at 6:00 PM',
  '0 9 * * 1': 'Every Monday at 9:00 AM'
}

// ── Tiers ────────────────────────────────────────────────────

export const TIER_MAP = Object.freeze({
  free: { label: 'Free', icon: 'i-lucide-circle-user', color: 'neutral' as const },
  pro: { label: 'Pro', icon: 'i-lucide-crown', color: 'primary' as const },
  business: { label: 'Business', icon: 'i-lucide-gem', color: 'info' as const }
})

export type TierKey = keyof typeof TIER_MAP

export function getTier(key: string) {
  return TIER_MAP[key as TierKey] ?? TIER_MAP.free
}

// ── Notifications ────────────────────────────────────────────

export const NOTIFICATION_EVENT_LABELS: Record<string, string> = {
  success: 'Completed',
  error: 'Failed',
  timeout: 'Timed out'
}

export const NOTIFICATION_EVENT_COLORS: Record<string, BadgeColor> = {
  success: 'success',
  error: 'error',
  timeout: 'warning'
}

export const NOTIFICATION_EVENT_ICONS: Record<string, string> = {
  success: 'i-lucide-circle-check',
  error: 'i-lucide-circle-x',
  timeout: 'i-lucide-clock'
}

export const NOTIFICATION_EVENT_ICON_CLASSES: Record<string, string> = {
  success: 'text-emerald-500 dark:text-emerald-400 bg-emerald-100 dark:bg-emerald-900/30',
  error: 'text-red-500 dark:text-red-400 bg-red-100 dark:bg-red-900/30',
  timeout: 'text-amber-500 dark:text-amber-400 bg-amber-100 dark:bg-amber-900/30'
}

// ── Run Status ──────────────────────────────────────────────

export const STATUS_COLORS = Object.freeze<Record<string, string>>({
  success: '#34d399',
  error: '#f87171',
  timeout: '#fbbf24',
  running: '#60a5fa',
  pending: '#9ca3af'
})

export const STATUS_LABELS = Object.freeze<Record<string, string>>({
  success: 'Success',
  error: 'Error',
  timeout: 'Timeout',
  running: 'Running',
  pending: 'Pending'
})

export const STATUS_ICONS = Object.freeze<Record<string, string>>({
  success: 'i-lucide-check-circle',
  error: 'i-lucide-x-circle',
  timeout: 'i-lucide-clock',
  running: 'i-lucide-loader',
  pending: 'i-lucide-circle-dashed'
})

// ── Error Categories ────────────────────────────────────────

export const ERROR_CATEGORY_COLORS = Object.freeze<Record<string, string>>({
  timeout: '#fbbf24',
  budget_exceeded: '#f97316',
  step_limit: '#a78bfa',
  rate_limit: '#60a5fa',
  tool_error: '#fb7185',
  other: '#9ca3af'
})

export const ERROR_CATEGORY_LABELS = Object.freeze<Record<string, string>>({
  timeout: 'Timeout',
  budget_exceeded: 'Budget Exceeded',
  step_limit: 'Step Limit',
  rate_limit: 'Rate Limited',
  tool_error: 'Tool Error',
  other: 'Other'
})

export const ERROR_CATEGORY_ICONS = Object.freeze<Record<string, string>>({
  timeout: 'i-lucide-clock',
  budget_exceeded: 'i-lucide-wallet',
  step_limit: 'i-lucide-list-ordered',
  rate_limit: 'i-lucide-gauge',
  tool_error: 'i-lucide-wrench',
  other: 'i-lucide-circle-help'
})

// ── Digest ─────────────────────────────────────────────────

export const DIGEST_OPTIONS = [
  { label: 'Off', value: 'off', description: 'No email digest', icon: 'i-lucide-bell-off' },
  { label: 'Daily', value: 'daily', description: 'Every day at 9:00 AM UTC', icon: 'i-lucide-calendar-clock' },
  { label: 'Weekly', value: 'weekly', description: 'Every Monday at 9:00 AM UTC', icon: 'i-lucide-calendar-range' }
] as const

// ── Audit Log ──────────────────────────────────────────────

export const AUDIT_ACTION_LABELS: Record<string, { label: string, icon: string, color: string, bg: string }> = {
  login: { label: 'Login', icon: 'i-lucide-log-in', color: 'text-emerald-500', bg: 'bg-emerald-100 dark:bg-emerald-900/30' },
  register: { label: 'Registration', icon: 'i-lucide-user-plus', color: 'text-blue-500', bg: 'bg-blue-100 dark:bg-blue-900/30' },
  password_changed: { label: 'Password Changed', icon: 'i-lucide-key', color: 'text-amber-500', bg: 'bg-amber-100 dark:bg-amber-900/30' },
  sessions_revoked: { label: 'Sessions Revoked', icon: 'i-lucide-shield-off', color: 'text-red-500', bg: 'bg-red-100 dark:bg-red-900/30' },
  account_deleted: { label: 'Account Deleted', icon: 'i-lucide-user-x', color: 'text-red-500', bg: 'bg-red-100 dark:bg-red-900/30' },
  oauth_login: { label: 'OAuth Login', icon: 'i-lucide-log-in', color: 'text-emerald-500', bg: 'bg-emerald-100 dark:bg-emerald-900/30' }
}

export function getAuditActionInfo(action: string) {
  return AUDIT_ACTION_LABELS[action] ?? { label: action, icon: 'i-lucide-activity', color: 'text-muted', bg: 'bg-muted/50' }
}

// ── Admin ───────────────────────────────────────────────────

export const ADMIN_USER_TIER_OPTIONS = [
  { label: 'All Tiers', value: undefined },
  { label: 'Free', value: 'free' },
  { label: 'Pro', value: 'pro' },
  { label: 'Business', value: 'business' }
]

export const ADMIN_USER_STATUS_OPTIONS = [
  { label: 'All Status', value: undefined },
  { label: 'Active', value: 'active' },
  { label: 'Banned', value: 'banned' }
]

export const ADMIN_USER_ROLE_OPTIONS = [
  { label: 'All Roles', value: undefined },
  { label: 'Admin', value: 'admin' },
  { label: 'User', value: 'user' }
]

export const ADMIN_USER_PROVIDER_OPTIONS = [
  { label: 'All Providers', value: undefined },
  { label: 'Email', value: 'email' },
  { label: 'Google', value: 'google' },
  { label: 'GitHub', value: 'github' }
]

export const ADMIN_USER_VERIFIED_OPTIONS = [
  { label: 'All', value: undefined },
  { label: 'Verified', value: 'verified' },
  { label: 'Unverified', value: 'unverified' }
]

export const ADMIN_USER_LOGIN_OPTIONS = [
  { label: 'All', value: undefined },
  { label: 'Has logged in', value: 'yes' },
  { label: 'Never logged in', value: 'no' }
]

// ── Admin Agents ─────────────────────────────────────────────

export const ADMIN_AGENT_STATUS_OPTIONS = [
  { label: 'All Status', value: undefined },
  { label: 'Active', value: 'active' },
  { label: 'Disabled', value: 'disabled' }
]

export const ADMIN_AGENT_VISIBILITY_OPTIONS = [
  { label: 'All Visibility', value: undefined },
  { label: 'Public', value: 'public' },
  { label: 'Private', value: 'private' }
]

export const ADMIN_AGENT_COLUMNS = [
  { accessorKey: 'agent', header: 'Agent' },
  { accessorKey: 'model', header: 'Model' },
  { accessorKey: 'stats', header: 'Stats' },
  { accessorKey: 'status', header: 'Status' },
  { accessorKey: 'created', header: 'Created' },
  { accessorKey: 'actions', header: '' }
]

// ── Admin Runs ──────────────────────────────────────────────

export const ADMIN_RUN_STATUS_OPTIONS = [
  { label: 'All Status', value: undefined },
  { label: 'Success', value: 'success' },
  { label: 'Error', value: 'error' },
  { label: 'Running', value: 'running' },
  { label: 'Timeout', value: 'timeout' },
  { label: 'Pending', value: 'pending' }
]

export const ADMIN_RUN_COLUMNS = [
  { accessorKey: 'task', header: 'Task' },
  { accessorKey: 'agent', header: 'Agent' },
  { accessorKey: 'model', header: 'Model' },
  { accessorKey: 'cost', header: 'Cost' },
  { accessorKey: 'status', header: 'Status' },
  { accessorKey: 'created', header: 'Created' },
  { accessorKey: 'actions', header: '' }
]

export const PAGE_SIZE_OPTIONS = [
  { label: '10 / page', value: 10 },
  { label: '20 / page', value: 20 },
  { label: '50 / page', value: 50 },
  { label: '100 / page', value: 100 }
]

export const ADMIN_USER_COLUMNS = [
  { accessorKey: 'user', header: 'User' },
  { accessorKey: 'tier', header: 'Tier' },
  { accessorKey: 'credits', header: 'Credits' },
  { accessorKey: 'activity', header: 'Activity' },
  { accessorKey: 'status', header: 'Status' },
  { accessorKey: 'joined', header: 'Joined' },
  { accessorKey: 'actions', header: '' }
]

// ── Admin Orgs ──────────────────────────────────────────────

export const ADMIN_ORG_STATUS_OPTIONS = [
  { label: 'All Status', value: undefined },
  { label: 'Active', value: 'active' },
  { label: 'Inactive', value: 'inactive' }
]

export const ADMIN_ORG_TIER_OPTIONS = [
  { label: 'All Tiers', value: undefined },
  { label: 'Free', value: 'free' },
  { label: 'Pro', value: 'pro' },
  { label: 'Business', value: 'business' }
]

export const ADMIN_ORG_COLUMNS = [
  { accessorKey: 'org', header: 'Organization' },
  { accessorKey: 'tier', header: 'Tier' },
  { accessorKey: 'credits', header: 'Credits' },
  { accessorKey: 'members', header: 'Members' },
  { accessorKey: 'status', header: 'Status' },
  { accessorKey: 'created', header: 'Created' },
  { accessorKey: 'actions', header: '' }
]

// ── Admin Tools ─────────────────────────────────────────────

export const ADMIN_TOOL_STATUS_OPTIONS = [
  { label: 'All Status', value: undefined },
  { label: 'Active', value: 'active' },
  { label: 'Inactive', value: 'inactive' }
]

export const ADMIN_TOOL_CATEGORY_OPTIONS = [
  { label: 'All Categories', value: undefined },
  { label: 'Web', value: 'web' },
  { label: 'Communication', value: 'communication' },
  { label: 'Data Processing', value: 'data' },
  { label: 'Development', value: 'code' },
  { label: 'File Management', value: 'file' },
  { label: 'Integration', value: 'integration' },
  { label: 'Media', value: 'media' }
]

export const TOOL_CATEGORY_LABELS: Record<string, string> = {
  web: 'Web',
  communication: 'Communication',
  data: 'Data Processing',
  code: 'Development',
  file: 'File Management',
  integration: 'Integration',
  media: 'Media'
}

export const TOOL_CATEGORY_ICONS: Record<string, string> = {
  web: 'i-lucide-globe',
  communication: 'i-lucide-mail',
  data: 'i-lucide-database',
  code: 'i-lucide-code',
  file: 'i-lucide-file',
  integration: 'i-lucide-plug',
  media: 'i-lucide-image'
}

export const TOOL_CATEGORY_COLORS: Record<string, string> = {
  web: 'text-blue-500',
  communication: 'text-green-500',
  data: 'text-purple-500',
  code: 'text-amber-500',
  file: 'text-cyan-500',
  integration: 'text-pink-500',
  media: 'text-orange-500'
}

// ── Timezone ────────────────────────────────────────────────

export const TIMEZONE_OPTIONS = [
  { label: 'UTC', value: 'UTC' },
  { label: 'US/Eastern', value: 'US/Eastern' },
  { label: 'US/Pacific', value: 'US/Pacific' },
  { label: 'Europe/London', value: 'Europe/London' },
  { label: 'Europe/Paris', value: 'Europe/Paris' },
  { label: 'Asia/Tokyo', value: 'Asia/Tokyo' },
  { label: 'Asia/Ho_Chi_Minh', value: 'Asia/Ho_Chi_Minh' },
  { label: 'Asia/Shanghai', value: 'Asia/Shanghai' },
  { label: 'Australia/Sydney', value: 'Australia/Sydney' }
]

// File upload constraints — synced with backend: app/config.py UPLOAD_*
export const UPLOAD_MAX_FILES = 5
export const UPLOAD_MAX_FILE_SIZE_MB = 10
export const UPLOAD_ALLOWED_TYPES = [
  'application/pdf',
  'text/plain',
  'text/csv',
  'text/markdown',
  'image/png',
  'image/jpeg',
  'image/webp',
]
