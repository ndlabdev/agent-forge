export interface StatusCounts {
  success: number
  error: number
  timeout: number
  pending: number
  running: number
}

export interface ModelUsageItem {
  model: string
  run_count: number
}

export interface DailyRunItem {
  date: string
  run_count: number
}

export interface TopAgentItem {
  agent_id: string
  agent_name: string
  run_count: number
  success_rate: number
}

export interface AnalyticsOverview {
  period_days: number
  total_runs: number
  status_counts: StatusCounts
  total_tokens: number
  total_cost: number
  total_credits_used: number
  avg_duration_ms: number | null
  model_usage: ModelUsageItem[]
  daily_runs: DailyRunItem[]
  top_agents: TopAgentItem[]
}

export type AnalyticsPeriod = 7 | 30 | 90
