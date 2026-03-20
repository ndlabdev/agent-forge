export type AlertMetric = 'error_rate' | 'consecutive_failures' | 'cost_per_day' | 'avg_duration' | 'run_count'
export type AlertOperator = 'gt' | 'gte' | 'lt' | 'lte'

export interface AlertRuleOut {
  id: string
  user_id: string
  agent_id: string | null
  agent_name: string | null
  name: string
  metric: AlertMetric
  operator: AlertOperator
  threshold: number
  window_minutes: number
  cooldown_minutes: number
  channel_in_app: boolean
  channel_email: boolean
  is_active: boolean
  last_triggered_at: string | null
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
  cooldown_minutes: number
  channel_in_app: boolean
  channel_email: boolean
}

export interface AlertRuleUpdate {
  name?: string
  metric?: AlertMetric
  operator?: AlertOperator
  threshold?: number
  window_minutes?: number
  cooldown_minutes?: number
  channel_in_app?: boolean
  channel_email?: boolean
  is_active?: boolean
}

export interface AlertEventOut {
  id: string
  rule_id: string
  rule_name: string | null
  user_id: string
  agent_id: string | null
  agent_name: string | null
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
