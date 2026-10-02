import type { BadgeColor } from '~/types/ui'
import type { PlatformKeyScope } from '~/types/platform-key'
import type { BatchRun, BatchItemStatus } from '~/types/batch-run'
import type { ApprovalStatus } from '~/types/approval'
import type { OrgRole } from '~/types/role'

export const DATE_FILTER_OPTIONS = [
  { label: 'Today', value: 'today' },
  { label: 'Last 7 days', value: '7d' },
  { label: 'Last 30 days', value: '30d' }
]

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

export const TIER_ORDER: Record<string, number> = { free: 0, pro: 1, business: 2 }

// ── HTTP Methods ────────────────────────────────────────────
// Radix Vue's <SelectItem> forbids empty-string values (it conflicts with
// the internal "no value" state that renders the placeholder). Use a
// non-empty sentinel `ALL` and map it to undefined at the call site.
export const HTTP_METHOD_ALL = 'ALL' as const

export const HTTP_METHOD_OPTIONS = [
  { label: 'All Methods', value: HTTP_METHOD_ALL },
  { label: 'GET', value: 'GET' },
  { label: 'POST', value: 'POST' },
  { label: 'PUT', value: 'PUT' },
  { label: 'PATCH', value: 'PATCH' },
  { label: 'DELETE', value: 'DELETE' }
]

// ── Notifications ────────────────────────────────────────────

export const NOTIFICATION_EVENT_LABELS: Record<string, string> = {
  success: 'Completed',
  error: 'Failed',
  timeout: 'Timed out',
  approval_needed: 'Approval'
}

export const NOTIFICATION_EVENT_COLORS: Record<string, BadgeColor> = {
  success: 'success',
  error: 'error',
  timeout: 'warning',
  approval_needed: 'warning'
}

export const NOTIFICATION_EVENT_ICONS: Record<string, string> = {
  success: 'i-lucide-circle-check',
  error: 'i-lucide-circle-x',
  timeout: 'i-lucide-clock',
  approval_needed: 'i-lucide-shield-alert'
}

export const NOTIFICATION_EVENT_ICON_CLASSES: Record<string, string> = {
  success: 'text-emerald-500 dark:text-emerald-400 bg-emerald-100 dark:bg-emerald-900/30',
  error: 'text-red-500 dark:text-red-400 bg-red-100 dark:bg-red-900/30',
  timeout: 'text-amber-500 dark:text-amber-400 bg-amber-100 dark:bg-amber-900/30',
  approval_needed: 'text-orange-500 dark:text-orange-400 bg-orange-100 dark:bg-orange-900/30'
}

// ── Run Status ──────────────────────────────────────────────

export const STATUS_COLORS = Object.freeze<Record<string, string>>({
  success: '#34d399',
  error: '#f87171',
  timeout: '#fbbf24',
  running: '#60a5fa',
  waiting_approval: '#fb923c',
  pending: '#9ca3af'
})

export const STATUS_LABELS = Object.freeze<Record<string, string>>({
  success: 'Success',
  error: 'Error',
  timeout: 'Timeout',
  running: 'Running',
  waiting_approval: 'Awaiting approval',
  pending: 'Pending'
})

export const STATUS_ICONS = Object.freeze<Record<string, string>>({
  success: 'i-lucide-check-circle',
  error: 'i-lucide-x-circle',
  timeout: 'i-lucide-clock',
  running: 'i-lucide-loader',
  waiting_approval: 'i-lucide-shield-alert',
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

export const REPORT_OPTIONS = [
  { label: 'Off', value: 'off', description: 'No scheduled report', icon: 'i-lucide-bell-off' },
  { label: 'Weekly', value: 'weekly', description: 'Cost & usage summary every Monday', icon: 'i-lucide-calendar-range' },
  { label: 'Monthly', value: 'monthly', description: 'Cost & usage summary on the 1st', icon: 'i-lucide-calendar' }
] as const

// ── Audit Log ──────────────────────────────────────────────

export const AUDIT_ACTION_LABELS: Record<string, { label: string, icon: string, color: string, bg: string }> = {
  'login': { label: 'Login', icon: 'i-lucide-log-in', color: 'text-emerald-500', bg: 'bg-emerald-100 dark:bg-emerald-900/30' },
  'register': { label: 'Registration', icon: 'i-lucide-user-plus', color: 'text-blue-500', bg: 'bg-blue-100 dark:bg-blue-900/30' },
  'password_changed': { label: 'Password Changed', icon: 'i-lucide-key', color: 'text-amber-500', bg: 'bg-amber-100 dark:bg-amber-900/30' },
  'sessions_revoked': { label: 'Sessions Revoked', icon: 'i-lucide-shield-off', color: 'text-red-500', bg: 'bg-red-100 dark:bg-red-900/30' },
  'account_deleted': { label: 'Account Deleted', icon: 'i-lucide-user-x', color: 'text-red-500', bg: 'bg-red-100 dark:bg-red-900/30' },
  'oauth_login': { label: 'OAuth Login', icon: 'i-lucide-log-in', color: 'text-emerald-500', bg: 'bg-emerald-100 dark:bg-emerald-900/30' },
  'login_failed': { label: 'Failed Login', icon: 'i-lucide-shield-alert', color: 'text-red-500', bg: 'bg-red-100 dark:bg-red-900/30' },
  '2fa_enabled': { label: '2FA Enabled', icon: 'i-lucide-shield-check', color: 'text-emerald-500', bg: 'bg-emerald-100 dark:bg-emerald-900/30' },
  '2fa_disabled': { label: '2FA Disabled', icon: 'i-lucide-shield-off', color: 'text-amber-500', bg: 'bg-amber-100 dark:bg-amber-900/30' },
  'api_key_created': { label: 'API Key Added', icon: 'i-lucide-key-round', color: 'text-blue-500', bg: 'bg-blue-100 dark:bg-blue-900/30' },
  'api_key_revoked': { label: 'API Key Revoked', icon: 'i-lucide-key-round', color: 'text-amber-500', bg: 'bg-amber-100 dark:bg-amber-900/30' }
}

export function getAuditActionInfo(action: string) {
  return AUDIT_ACTION_LABELS[action] ?? { label: action, icon: 'i-lucide-activity', color: 'text-muted', bg: 'bg-muted/50' }
}

// Options for the audit-log action filter dropdown. Radix's SelectItem forbids
// empty-string values, so "all" is a non-empty sentinel mapped to undefined at
// the call site (same pattern as HTTP_METHOD_ALL above).
export const AUDIT_ACTION_ALL = 'all' as const

export const AUDIT_ACTION_FILTER_OPTIONS = [
  { label: 'All events', value: AUDIT_ACTION_ALL },
  { label: 'Login', value: 'login' },
  { label: 'Failed Login', value: 'login_failed' },
  { label: 'Password Changed', value: 'password_changed' },
  { label: 'Sessions Revoked', value: 'sessions_revoked' },
  { label: '2FA Enabled', value: '2fa_enabled' },
  { label: '2FA Disabled', value: '2fa_disabled' },
  { label: 'API Key Added', value: 'api_key_created' },
  { label: 'API Key Revoked', value: 'api_key_revoked' }
]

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

export const OAUTH_PROVIDER_LABELS: Record<string, string> = {
  google: 'Google',
  github: 'GitHub'
}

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
  { label: 'Awaiting approval', value: 'waiting_approval' },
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

export const ADMIN_CHAT_SESSION_COLUMNS = [
  { accessorKey: 'title', header: 'Title' },
  { accessorKey: 'agent', header: 'Agent' },
  { accessorKey: 'owner', header: 'Owner' },
  { accessorKey: 'messages', header: 'Msgs' },
  { accessorKey: 'tokens', header: 'Tokens' },
  { accessorKey: 'cost', header: 'Cost' },
  { accessorKey: 'lastActivity', header: 'Last activity' },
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
  // UTC
  { label: '(GMT+00:00) UTC', value: 'UTC' },

  // Americas
  { label: '(GMT-10:00) Hawaii', value: 'Pacific/Honolulu' },
  { label: '(GMT-09:00) Alaska', value: 'America/Anchorage' },
  { label: '(GMT-08:00) Pacific Time — Los Angeles', value: 'America/Los_Angeles' },
  { label: '(GMT-07:00) Mountain Time — Denver', value: 'America/Denver' },
  { label: '(GMT-06:00) Central Time — Chicago', value: 'America/Chicago' },
  { label: '(GMT-05:00) Eastern Time — New York', value: 'America/New_York' },
  { label: '(GMT-04:00) Atlantic — Halifax', value: 'America/Halifax' },
  { label: '(GMT-03:00) Buenos Aires', value: 'America/Argentina/Buenos_Aires' },
  { label: '(GMT-03:00) São Paulo', value: 'America/Sao_Paulo' },
  { label: '(GMT-06:00) Mexico City', value: 'America/Mexico_City' },
  { label: '(GMT-05:00) Bogota', value: 'America/Bogota' },
  { label: '(GMT-05:00) Lima', value: 'America/Lima' },
  { label: '(GMT-04:00) Santiago', value: 'America/Santiago' },
  { label: '(GMT-03:30) Newfoundland', value: 'America/St_Johns' },

  // Europe
  { label: '(GMT+00:00) London', value: 'Europe/London' },
  { label: '(GMT+01:00) Paris', value: 'Europe/Paris' },
  { label: '(GMT+01:00) Berlin', value: 'Europe/Berlin' },
  { label: '(GMT+01:00) Madrid', value: 'Europe/Madrid' },
  { label: '(GMT+01:00) Rome', value: 'Europe/Rome' },
  { label: '(GMT+01:00) Amsterdam', value: 'Europe/Amsterdam' },
  { label: '(GMT+02:00) Athens', value: 'Europe/Athens' },
  { label: '(GMT+02:00) Bucharest', value: 'Europe/Bucharest' },
  { label: '(GMT+02:00) Helsinki', value: 'Europe/Helsinki' },
  { label: '(GMT+02:00) Istanbul', value: 'Europe/Istanbul' },
  { label: '(GMT+03:00) Moscow', value: 'Europe/Moscow' },

  // Africa & Middle East
  { label: '(GMT+01:00) Lagos', value: 'Africa/Lagos' },
  { label: '(GMT+02:00) Cairo', value: 'Africa/Cairo' },
  { label: '(GMT+02:00) Johannesburg', value: 'Africa/Johannesburg' },
  { label: '(GMT+03:00) Nairobi', value: 'Africa/Nairobi' },
  { label: '(GMT+03:00) Riyadh', value: 'Asia/Riyadh' },
  { label: '(GMT+03:30) Tehran', value: 'Asia/Tehran' },
  { label: '(GMT+04:00) Dubai', value: 'Asia/Dubai' },

  // South & Central Asia
  { label: '(GMT+04:30) Kabul', value: 'Asia/Kabul' },
  { label: '(GMT+05:00) Karachi', value: 'Asia/Karachi' },
  { label: '(GMT+05:30) Mumbai', value: 'Asia/Kolkata' },
  { label: '(GMT+05:45) Kathmandu', value: 'Asia/Kathmandu' },
  { label: '(GMT+06:00) Dhaka', value: 'Asia/Dhaka' },
  { label: '(GMT+06:30) Yangon', value: 'Asia/Yangon' },

  // East & Southeast Asia
  { label: '(GMT+07:00) Bangkok', value: 'Asia/Bangkok' },
  { label: '(GMT+07:00) Ho Chi Minh City', value: 'Asia/Ho_Chi_Minh' },
  { label: '(GMT+07:00) Jakarta', value: 'Asia/Jakarta' },
  { label: '(GMT+08:00) Singapore', value: 'Asia/Singapore' },
  { label: '(GMT+08:00) Kuala Lumpur', value: 'Asia/Kuala_Lumpur' },
  { label: '(GMT+08:00) Shanghai', value: 'Asia/Shanghai' },
  { label: '(GMT+08:00) Hong Kong', value: 'Asia/Hong_Kong' },
  { label: '(GMT+08:00) Taipei', value: 'Asia/Taipei' },
  { label: '(GMT+08:00) Perth', value: 'Australia/Perth' },
  { label: '(GMT+09:00) Tokyo', value: 'Asia/Tokyo' },
  { label: '(GMT+09:00) Seoul', value: 'Asia/Seoul' },

  // Oceania
  { label: '(GMT+09:30) Adelaide', value: 'Australia/Adelaide' },
  { label: '(GMT+10:00) Sydney', value: 'Australia/Sydney' },
  { label: '(GMT+10:00) Melbourne', value: 'Australia/Melbourne' },
  { label: '(GMT+10:00) Brisbane', value: 'Australia/Brisbane' },
  { label: '(GMT+12:00) Auckland', value: 'Pacific/Auckland' },
  { label: '(GMT+13:00) Samoa', value: 'Pacific/Apia' }
]

// ── Workflow Conditions ────────────────────────────────────

export const CONDITION_OPERATORS = [
  { value: 'contains', label: 'Contains' },
  { value: 'not_contains', label: 'Does not contain' },
  { value: 'equals', label: 'Equals' },
  { value: 'not_equals', label: 'Does not equal' },
  { value: 'regex_match', label: 'Matches regex' },
  { value: 'is_empty', label: 'Is empty' },
  { value: 'is_not_empty', label: 'Is not empty' }
] as const

export const VALUE_LESS_OPERATORS = new Set(['is_empty', 'is_not_empty'])

export function getOperatorLabel(op: string): string {
  return CONDITION_OPERATORS.find(o => o.value === op)?.label ?? op
}

// File upload constraints — synced with backend: app/config.py UPLOAD_*
// ── Alert constants ─────────────────────────────────────────
export const ALERT_METRIC_LABELS: Record<string, string> = {
  error_rate: 'Error Rate',
  consecutive_failures: 'Consecutive Failures',
  cost_per_day: 'Daily Cost',
  avg_duration: 'Avg Duration',
  run_count: 'Run Count'
}

export const ALERT_OPERATOR_LABELS: Record<string, string> = {
  gt: '>',
  gte: '>=',
  lt: '<',
  lte: '<='
}

export const ALERT_METRIC_OPTIONS = [
  { label: 'Error Rate (%)', value: 'error_rate' },
  { label: 'Consecutive Failures', value: 'consecutive_failures' },
  { label: 'Daily Cost ($)', value: 'cost_per_day' },
  { label: 'Avg Duration (ms)', value: 'avg_duration' },
  { label: 'Run Count', value: 'run_count' }
]

export const ALERT_OPERATOR_OPTIONS = [
  { label: '> Greater than', value: 'gt' },
  { label: '>= Greater or equal', value: 'gte' },
  { label: '< Less than', value: 'lt' },
  { label: '<= Less or equal', value: 'lte' }
]

export const ALERT_METRIC_ICONS: Record<string, string> = {
  error_rate: 'i-lucide-alert-triangle',
  consecutive_failures: 'i-lucide-x-circle',
  cost_per_day: 'i-lucide-dollar-sign',
  avg_duration: 'i-lucide-timer',
  run_count: 'i-lucide-activity'
}

// ── Platform Keys ──────────────────────────────────────────

export const VALID_SCOPES = [
  'agents:read',
  'agents:write',
  'runs:read',
  'runs:create',
  'workflows:read',
  'workflows:write',
  'workflows:run',
  'kb:read',
  'kb:write',
  'schedules:read',
  'schedules:write',
  'chat:create',
  'chat:read',
  'chat:update',
  'chat:delete'
] as const

export const SCOPE_LABELS: Record<PlatformKeyScope, string> = {
  'agents:read': 'Read Agents',
  'agents:write': 'Write Agents',
  'runs:read': 'Read Runs',
  'runs:create': 'Create Runs',
  'workflows:read': 'Read Workflows',
  'workflows:write': 'Write Workflows',
  'workflows:run': 'Run Workflows',
  'kb:read': 'Read Knowledge Bases',
  'kb:write': 'Write Knowledge Bases',
  'schedules:read': 'Read Schedules',
  'schedules:write': 'Write Schedules',
  'chat:create': 'Create Chat Sessions',
  'chat:read': 'Read Chat Sessions',
  'chat:update': 'Update Chat Sessions',
  'chat:delete': 'Delete Chat Sessions'
}

export const VALID_WEBHOOK_EVENTS = [
  'run.completed',
  'run.failed',
  'workflow_run.completed',
  'workflow_run.failed'
] as const

// ── HTTP Method Colors ─────────────────────────────────────

export const HTTP_METHOD_COLORS: Record<string, string> = {
  GET: 'text-emerald-600 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-950/40',
  POST: 'text-blue-600 dark:text-blue-400 bg-blue-50 dark:bg-blue-950/40',
  PUT: 'text-amber-600 dark:text-amber-400 bg-amber-50 dark:bg-amber-950/40',
  DELETE: 'text-red-600 dark:text-red-400 bg-red-50 dark:bg-red-950/40'
}

// ── Plan credit allowance (single source of truth) ─────────
// Must match backend PLAN_CONFIG in app/api/v1/billing.py and User.credits
// default in app/models/user.py. See docs/PRICING.md.
export const TIER_CREDITS: Record<'free' | 'pro' | 'business', number> = {
  free: 150,
  pro: 1200,
  business: 4000
}

// ── Rate Limits ────────────────────────────────────────────

export const RATE_LIMITS = [
  { tier: 'Free', limit: '60/min' },
  { tier: 'Pro', limit: '300/min' },
  { tier: 'Business', limit: '600/min' }
] as const

// ── Fine-tune ──────────────────────────────────────────────

// Must match the Literal in backend schemas/fine_tune.py (OpenAI's currently
// fine-tunable models).
export const FINE_TUNE_BASE_MODELS = [
  { label: 'GPT-4.1 Mini', value: 'gpt-4.1-mini-2025-04-14' },
  { label: 'GPT-4.1', value: 'gpt-4.1-2025-04-14' },
  { label: 'GPT-4.1 Nano', value: 'gpt-4.1-nano-2025-04-14' }
]

export const FINE_TUNE_DEFAULT_BASE_MODEL = 'gpt-4.1-mini-2025-04-14'
export const FINE_TUNE_MIN_DATASET_RUNS = 10
export const FINE_TUNE_MIN_EPOCHS = 1
export const FINE_TUNE_MAX_EPOCHS = 10
export const FINE_TUNE_DEFAULT_EPOCHS = 3

export const FINE_TUNE_ACTIVE_STATUSES = new Set(['pending', 'validating', 'running'])
export const FINE_TUNE_STATUS_SUCCEEDED = 'succeeded'

// ── Rating ──────────────────────────────────────────────────
export const RATING_POSITIVE = 1
export const RATING_NEGATIVE = -1

export const FINE_TUNE_JOB_STATUS_COLORS = Object.freeze<Record<string, BadgeColor>>({
  pending: 'neutral',
  validating: 'warning',
  running: 'info',
  succeeded: 'success',
  failed: 'error',
  cancelled: 'neutral'
})

// ── A/B Testing ────────────────────────────────────────────

export const AB_TEST_MAX_VARIANTS = 5
export const AB_TEST_MIN_VARIANTS = 2
export const AB_TEST_MAX_TASKS = 20

export const AB_TEST_ACTIVE_STATUSES = new Set(['draft', 'running'])

export const AB_TEST_STATUS_COLORS = Object.freeze<Record<string, BadgeColor>>({
  draft: 'neutral',
  running: 'info',
  completed: 'success',
  failed: 'error',
  cancelled: 'neutral'
})

export const AB_TEST_STATUS_LABELS = Object.freeze<Record<string, string>>({
  draft: 'Draft',
  running: 'Running',
  completed: 'Completed',
  failed: 'Failed',
  cancelled: 'Cancelled'
})

export const AB_TEST_STATUS_ICONS = Object.freeze<Record<string, string>>({
  draft: 'i-lucide-file-edit',
  running: 'i-lucide-loader',
  completed: 'i-lucide-check-circle',
  failed: 'i-lucide-x-circle',
  cancelled: 'i-lucide-ban'
})

// ── A/B Test Variant Colors ─────────────────────────────────

export const AB_TEST_VARIANT_COLORS = ['blue', 'violet', 'amber', 'rose', 'cyan'] as const

export const AB_TEST_VARIANT_COLOR_MAP: Record<string, { bg: string, text: string, border: string }> = {
  blue: { bg: 'bg-blue-50 dark:bg-blue-950/40', text: 'text-blue-700 dark:text-blue-300', border: 'border-blue-200 dark:border-blue-800' },
  violet: { bg: 'bg-violet-50 dark:bg-violet-950/40', text: 'text-violet-700 dark:text-violet-300', border: 'border-violet-200 dark:border-violet-800' },
  amber: { bg: 'bg-amber-50 dark:bg-amber-950/40', text: 'text-amber-700 dark:text-amber-300', border: 'border-amber-200 dark:border-amber-800' },
  rose: { bg: 'bg-rose-50 dark:bg-rose-950/40', text: 'text-rose-700 dark:text-rose-300', border: 'border-rose-200 dark:border-rose-800' },
  cyan: { bg: 'bg-cyan-50 dark:bg-cyan-950/40', text: 'text-cyan-700 dark:text-cyan-300', border: 'border-cyan-200 dark:border-cyan-800' }
}

export function getVariantColor(i: number): string {
  return AB_TEST_VARIANT_COLORS[i % AB_TEST_VARIANT_COLORS.length] ?? 'blue'
}

// ── Admin: Common Active/Inactive filter ────────────────────

export const ADMIN_ACTIVE_STATUS_OPTIONS = [
  { label: 'All Status', value: undefined },
  { label: 'Active', value: 'active' },
  { label: 'Inactive', value: 'inactive' }
]

// ── Admin: AI Models ────────────────────────────────────────

export const ADMIN_AI_MODEL_PROVIDER_OPTIONS = [
  { label: 'All Providers', value: undefined },
  { label: 'Anthropic', value: 'anthropic' },
  { label: 'OpenAI', value: 'openai' },
  { label: 'Google', value: 'google' },
  { label: 'Meta', value: 'meta' }
]

export const ADMIN_AI_MODEL_COLUMNS = [
  { accessorKey: 'model', header: 'Model' },
  { accessorKey: 'provider', header: 'Provider' },
  { accessorKey: 'credit_cost', header: 'Credit Cost' },
  { accessorKey: 'features', header: 'Features' },
  { accessorKey: 'status', header: 'Status' },
  { accessorKey: 'actions', header: '' }
]

// ── Admin: Workflows ────────────────────────────────────────

export const ADMIN_WORKFLOW_COLUMNS = [
  { accessorKey: 'name', header: 'Name' },
  { accessorKey: 'steps', header: 'Steps' },
  { accessorKey: 'owner', header: 'Owner' },
  { accessorKey: 'status', header: 'Status' },
  { accessorKey: 'created_at', header: 'Created' },
  { accessorKey: 'actions', header: '' }
]

export const ADMIN_WORKFLOW_RUN_COLUMNS = [
  { accessorKey: 'workflow', header: 'Workflow' },
  { accessorKey: 'status', header: 'Status' },
  { accessorKey: 'progress', header: 'Progress' },
  { accessorKey: 'credits', header: 'Credits' },
  { accessorKey: 'owner', header: 'Owner' },
  { accessorKey: 'created_at', header: 'Created' },
  { accessorKey: 'actions', header: '' }
]

// ── Admin: Knowledge Bases ──────────────────────────────────

export const ADMIN_KB_COLUMNS = [
  { accessorKey: 'name', header: 'Name' },
  { accessorKey: 'documents', header: 'Documents' },
  { accessorKey: 'size', header: 'Size' },
  { accessorKey: 'owner', header: 'Owner' },
  { accessorKey: 'status', header: 'Status' },
  { accessorKey: 'created_at', header: 'Created' },
  { accessorKey: 'actions', header: '' }
]

// ── Admin: Marketplace Reviews ──────────────────────────────

export const ADMIN_REVIEW_RATING_OPTIONS = [
  { label: 'All Ratings', value: undefined },
  { label: '1 Star', value: 1 },
  { label: '2 Stars', value: 2 },
  { label: '3 Stars', value: 3 },
  { label: '4 Stars', value: 4 },
  { label: '5 Stars', value: 5 }
]

export const ADMIN_REVIEW_COLUMNS = [
  { accessorKey: 'agent', header: 'Agent' },
  { accessorKey: 'user', header: 'User' },
  { accessorKey: 'rating', header: 'Rating' },
  { accessorKey: 'comment', header: 'Comment' },
  { accessorKey: 'created_at', header: 'Created' },
  { accessorKey: 'actions', header: '' }
]

export const REVIEW_MAX_STARS = 5

// ── Admin: Custom Tools ─────────────────────────────────────

export const ADMIN_CUSTOM_TOOL_COLUMNS = [
  { accessorKey: 'name', header: 'Name' },
  { accessorKey: 'auth_type', header: 'Auth Type' },
  { accessorKey: 'owner', header: 'Owner' },
  { accessorKey: 'status', header: 'Status' },
  { accessorKey: 'created_at', header: 'Created' },
  { accessorKey: 'actions', header: '' }
]

// ── Admin: MCP Servers ──────────────────────────────────────

export const ADMIN_MCP_SERVER_COLUMNS = [
  { accessorKey: 'name', header: 'Name' },
  { accessorKey: 'url', header: 'URL' },
  { accessorKey: 'tools', header: 'Tools' },
  { accessorKey: 'owner', header: 'Owner' },
  { accessorKey: 'created_at', header: 'Created' }
]

// ── Admin: Schedules ────────────────────────────────────────

export const ADMIN_SCHEDULE_COLUMNS = [
  { accessorKey: 'agent', header: 'Agent' },
  { accessorKey: 'cron', header: 'Cron' },
  { accessorKey: 'timezone', header: 'Timezone' },
  { accessorKey: 'task_description', header: 'Task' },
  { accessorKey: 'status', header: 'Status' },
  { accessorKey: 'next_run', header: 'Next Run' },
  { accessorKey: 'owner', header: 'Owner' }
]

// ── Admin: Webhooks ─────────────────────────────────────────

export const ADMIN_WEBHOOK_COLUMNS = [
  { accessorKey: 'agent', header: 'Agent' },
  { accessorKey: 'status', header: 'Status' },
  { accessorKey: 'failures', header: 'Failures' },
  { accessorKey: 'owner', header: 'Owner' },
  { accessorKey: 'created_at', header: 'Created' }
]

// ── Admin: A/B Tests ────────────────────────────────────────

export const ADMIN_AB_TEST_STATUS_OPTIONS = [
  { label: 'All Status', value: undefined },
  { label: 'Draft', value: 'draft' },
  { label: 'Running', value: 'running' },
  { label: 'Completed', value: 'completed' },
  { label: 'Cancelled', value: 'cancelled' }
]

export const ADMIN_AB_TEST_COLUMNS = [
  { accessorKey: 'name', header: 'Name' },
  { accessorKey: 'agent', header: 'Agent' },
  { accessorKey: 'status', header: 'Status' },
  { accessorKey: 'variants', header: 'Variants' },
  { accessorKey: 'owner', header: 'Owner' },
  { accessorKey: 'created_at', header: 'Created' },
  { accessorKey: 'actions', header: '' }
]

// ── Admin: Fine-Tuning ──────────────────────────────────────

export const ADMIN_FINE_TUNE_STATUS_OPTIONS = [
  { label: 'All Status', value: undefined },
  { label: 'Pending', value: 'pending' },
  { label: 'Running', value: 'running' },
  { label: 'Completed', value: 'completed' },
  { label: 'Failed', value: 'failed' }
]

export const ADMIN_FINE_TUNE_COLUMNS = [
  { accessorKey: 'agent', header: 'Agent' },
  { accessorKey: 'base_model', header: 'Base Model' },
  { accessorKey: 'status', header: 'Status' },
  { accessorKey: 'owner', header: 'Owner' },
  { accessorKey: 'created_at', header: 'Created' },
  { accessorKey: 'actions', header: '' }
]

// ── Admin: Alert Rules ──────────────────────────────────────

export const ADMIN_ALERT_METRIC_OPTIONS = [
  { label: 'All Metrics', value: undefined },
  ...ALERT_METRIC_OPTIONS
]

export const ADMIN_ALERT_RULE_COLUMNS = [
  { accessorKey: 'name', header: 'Name' },
  { accessorKey: 'metric', header: 'Metric' },
  { accessorKey: 'operator', header: 'Condition' },
  { accessorKey: 'threshold', header: 'Threshold' },
  { accessorKey: 'status', header: 'Status' },
  { accessorKey: 'owner', header: 'Owner' },
  { accessorKey: 'created_at', header: 'Created' },
  { accessorKey: 'actions', header: '' }
]

// ── Admin: Platform Keys ────────────────────────────────────

export const ADMIN_PLATFORM_KEY_COLUMNS = [
  { accessorKey: 'name', header: 'Name' },
  { accessorKey: 'key_prefix', header: 'Key Prefix' },
  { accessorKey: 'scopes', header: 'Scopes' },
  { accessorKey: 'status', header: 'Status' },
  { accessorKey: 'last_used', header: 'Last Used' },
  { accessorKey: 'owner', header: 'Owner' },
  { accessorKey: 'created_at', header: 'Created' },
  { accessorKey: 'actions', header: '' }
]

export const PLATFORM_KEY_MAX_VISIBLE_SCOPES = 3

// ── Upload ─────────────────────────────────────────────────

export const UPLOAD_MAX_FILES = 5
export const UPLOAD_MAX_FILE_SIZE_MB = 10
// Audio is transcribed server-side; allow a larger ceiling (OpenAI caps at 25MB).
export const UPLOAD_AUDIO_MAX_FILE_SIZE_MB = 25
export const UPLOAD_ALLOWED_TYPES = [
  'application/pdf',
  'text/plain',
  'text/csv',
  'text/markdown',
  'image/png',
  'image/jpeg',
  'image/webp',
  // Audio (transcribed to text by the backend)
  'audio/mpeg',
  'audio/mp3',
  'audio/wav',
  'audio/x-wav',
  'audio/webm',
  'audio/mp4',
  'audio/x-m4a',
  'audio/m4a',
  'audio/ogg'
]

export const UPLOAD_IMAGE_TYPES = ['image/png', 'image/jpeg', 'image/webp']
export const UPLOAD_AUDIO_TYPES = [
  'audio/mpeg',
  'audio/mp3',
  'audio/wav',
  'audio/x-wav',
  'audio/webm',
  'audio/mp4',
  'audio/x-m4a',
  'audio/m4a',
  'audio/ogg'
]

// Tier-based multi-modal limits — mirrors backend TIER_IMAGE_LIMITS in engine.py
export type UserTier = 'free' | 'pro' | 'business'

export interface ImageLimits {
  maxImages: number
  maxImageSizeMb: number
}

export const TIER_IMAGE_LIMITS: Record<UserTier, ImageLimits> = {
  free: { maxImages: 1, maxImageSizeMb: 5 },
  pro: { maxImages: 5, maxImageSizeMb: 10 },
  business: { maxImages: 10, maxImageSizeMb: 20 }
}

export function getImageLimits(tier: UserTier | string | undefined): ImageLimits {
  if (tier && tier in TIER_IMAGE_LIMITS) {
    return TIER_IMAGE_LIMITS[tier as UserTier]
  }
  return TIER_IMAGE_LIMITS.free
}

export interface AudioLimits {
  maxAudio: number
  maxAudioSizeMb: number
}

// Mirrors backend TIER_AUDIO_LIMITS in engine.py — audio is a paid-tier feature.
export const TIER_AUDIO_LIMITS: Record<UserTier, AudioLimits> = {
  free: { maxAudio: 0, maxAudioSizeMb: 0 },
  pro: { maxAudio: 2, maxAudioSizeMb: 25 },
  business: { maxAudio: 5, maxAudioSizeMb: 25 }
}

export function getAudioLimits(tier: UserTier | string | undefined): AudioLimits {
  if (tier && tier in TIER_AUDIO_LIMITS) {
    return TIER_AUDIO_LIMITS[tier as UserTier]
  }
  return TIER_AUDIO_LIMITS.free
}

// ── Batch Run ──────────────────────────────────────────────

export const BATCH_STATUS_COLORS: Record<BatchRun['status'], BadgeColor> = {
  pending: 'neutral',
  running: 'info',
  completed: 'success',
  cancelled: 'neutral'
}

export const BATCH_ITEM_STATUS_COLORS: Record<BatchItemStatus, BadgeColor> = {
  pending: 'neutral',
  running: 'info',
  success: 'success',
  error: 'error',
  timeout: 'warning',
  cancelled: 'neutral'
}

// ── Approvals ──────────────────────────────────────────────

export const APPROVAL_STATUS_COLORS: Record<ApprovalStatus, BadgeColor> = {
  pending: 'warning',
  approved: 'success',
  rejected: 'error',
  expired: 'neutral'
}

export const APPROVAL_TIMEOUT_OPTIONS = [
  { value: 60, label: '1 minute' },
  { value: 300, label: '5 minutes' },
  { value: 600, label: '10 minutes' },
  { value: 1800, label: '30 minutes' },
  { value: 3600, label: '1 hour' },
  { value: 14400, label: '4 hours' },
  { value: 43200, label: '12 hours' },
  { value: 86400, label: '24 hours' }
]

// ── Roles ──────────────────────────────────────────────────

export const ROLE_LABELS: Record<OrgRole, string> = {
  owner: 'Owner',
  admin: 'Admin',
  editor: 'Editor',
  viewer: 'Viewer'
}

export const ASSIGNABLE_ROLES: OrgRole[] = ['admin', 'editor', 'viewer']

export const ROLE_BADGE_COLORS: Record<OrgRole, BadgeColor> = {
  owner: 'primary',
  admin: 'info',
  editor: 'success',
  viewer: 'neutral'
}
