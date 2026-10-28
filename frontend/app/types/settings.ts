/** docs/SETTINGS_PLAN.md: what the Settings menu shows, your sessions, the security log. */

export interface SettingsSummary {
  two_factor: boolean
  has_password: boolean
  provider_keys: number
  secrets: number
  org_secrets: number
  platform_keys: number
  trace_exports: number
  failed_sign_ins_30d: number
  sessions: number
  credits: number
  /** Below how many credits you're told; null: off. */
  low_credit: number | null
  monthly_budget: number | null
  email_notifications: boolean
  email_digest: 'off' | 'daily' | 'weekly'
  timezone: string | null
  org: { id: string, name: string, role: string, members: number } | null
}

export interface SessionOut {
  id: string
  current: boolean
  /** "Chrome on macOS"; null for a session from before devices were kept. */
  device: string | null
  ip: string | null
  signed_in_at: string | null
  last_active_at: string | null
}

export type AuditGroup = 'security' | 'signin' | 'tools' | 'agents' | 'prompts' | 'org'

/** One line of the security log: the same event, device and details on one day, ×count. */
export interface AuditItem {
  id: string
  action: string
  group: AuditGroup
  label: string
  icon: string
  tone: 'error' | 'warning' | 'success' | 'info' | 'neutral'
  details: string | null
  ip_address: string | null
  device: string | null
  count: number
  first_at: string
  created_at: string
  day: string
}

export interface AuditListResponse {
  status: string
  data: AuditItem[]
  meta: { next_cursor: string | null, groups: Record<AuditGroup, number>, total: number }
}
