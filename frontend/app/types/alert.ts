export type AlertMetric = 'error_rate' | 'consecutive_failures' | 'credits_per_day' | 'cost_per_day' | 'avg_duration' | 'run_count' | 'guardrail_flags'
export type AlertOperator = 'gt' | 'gte' | 'lt' | 'lte'
/** Where a rule stands as of its last check. */
export type AlertState = 'ok' | 'firing' | 'quiet'
/** While an incident lasts, remind every so often (0: never). */
export type RemindMinutes = 0 | 60 | 360 | 1440

export interface AlertRuleOut {
  id: string
  user_id: string
  org_id: string | null
  agent_id: string | null
  agent_name: string | null
  name: string
  metric: AlertMetric
  operator: AlertOperator
  threshold: number
  window_minutes: number
  min_runs: number
  remind_minutes: RemindMinutes
  notify_resolved: boolean
  channel_in_app: boolean
  channel_email: boolean
  is_active: boolean
  muted_until: string | null
  state: AlertState
  last_value: number | null
  last_checked_at: string | null
  last_triggered_at: string | null
  open_incidents: number
  /** When its agent (or, on every agent, its space) last ran a run it counts. */
  last_run_at: string | null
  created_at: string
  updated_at: string
}

export interface AlertRuleCreate {
  agent_id: string | null
  name: string
  metric: AlertMetric
  operator: AlertOperator
  threshold: number
  window_minutes: number
  min_runs: number
  remind_minutes: RemindMinutes
  notify_resolved: boolean
  channel_in_app: boolean
  channel_email: boolean
}

export interface AlertRuleUpdate {
  name?: string
  operator?: AlertOperator
  threshold?: number
  window_minutes?: number
  min_runs?: number
  remind_minutes?: RemindMinutes
  notify_resolved?: boolean
  channel_in_app?: boolean
  channel_email?: boolean
  is_active?: boolean
}

export type AlertPreviewRequest = Pick<AlertRuleCreate, 'agent_id' | 'metric' | 'operator' | 'threshold' | 'window_minutes' | 'min_runs'>

export interface AlertPreview {
  incidents: number
  open_now: number
  agents: { agent_id: string, agent_name: string | null, incidents: number, open: boolean, first: string, since: string | null }[]
  agent_count: number
  runs: number
  failed: number
  capped: boolean
}

export interface AlertIncidentContext {
  agent?: string
  runs?: number
  failed?: number
  reasons?: { code: string, count: number }[]
  recent_failures?: { id: string, at: string }[]
  last_run_at?: string | null
  schedules_on?: number
  in_a_row?: number
  failing_since?: string | null
  last_success_at?: string | null
  /** Made from the alerts sent before incidents (their own words). */
  migrated?: boolean
  message?: string
}

export interface AlertIncidentOut {
  id: string
  rule_id: string
  rule_name: string
  agent_id: string | null
  agent_name: string
  metric: AlertMetric
  operator: AlertOperator
  threshold: number
  window_minutes: number
  started_at: string
  ended_at: string | null
  value: number
  peak: number
  headline: string
  detail: string
  context: AlertIncidentContext
  migrated: boolean
  muted: boolean
  reminders: number
  last_notified_at: string | null
  told?: { kind: 'started' | 'reminder' | 'resolved', at: string, message: string }[]
}

export interface AlertIncidentListResponse {
  status: string
  data: AlertIncidentOut[]
  meta: { next_cursor: string | null, total: number }
}

export interface AlertSummary {
  open_incidents: number
  rules: number
  rules_on: number
  unwatched: { agent_id: string, agent_name: string, runs: number, failed: number }[]
  /** The alerts sent before incidents, put together per rule. */
  before: { rule_id: string, rule_name: string, incidents: number, alerts: number, first: string, last: string }[]
  tier: string
}

export interface AlertEventOut {
  id: string
  rule_id: string
  rule_name: string | null
  user_id: string
  agent_id: string | null
  agent_name: string | null
  incident_id: string | null
  kind: 'started' | 'reminder' | 'resolved'
  metric: AlertMetric
  metric_value: number
  threshold: number
  operator: AlertOperator
  message: string
  created_at: string
}

export interface AlertStats {
  total_rules: number
  active_rules: number
  events_24h: number
  open_incidents: number
}

export interface AlertEventListMeta {
  next_cursor: string | null
  total: number
}

export interface AlertEventListResponse {
  status: string
  data: AlertEventOut[]
  meta: AlertEventListMeta
}
