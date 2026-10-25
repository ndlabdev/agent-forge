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

export interface PreviousPeriodComparison {
  total_runs: number
  total_tokens: number
  total_cost: number
  total_credits_used: number
  success_count: number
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
  previous: PreviousPeriodComparison | null
}

export type AnalyticsPeriod = 7 | 30 | 90

export interface AnalyticsDateRange {
  start: string // YYYY-MM-DD
  end: string // YYYY-MM-DD
}

export type AnalyticsFilter
  = | { type: 'preset', period: AnalyticsPeriod }
    | { type: 'custom', range: AnalyticsDateRange }

// ── Error Trends ──────────────────────────────────────────────

export interface DailyErrorItem {
  date: string
  error_count: number
  total_count: number
  error_rate: number
}

export interface ErrorCategoryItem {
  category: string
  count: number
}

export interface ErrorTrendData {
  period_days: number
  daily: DailyErrorItem[]
  categories: ErrorCategoryItem[]
}

// ── Cost Trends ───────────────────────────────────────────────

export interface DailyCostItem {
  date: string
  total_cost: number
  total_tokens: number
  run_count: number
}

export interface CostTrendData {
  period_days: number
  daily: DailyCostItem[]
  total_cost: number
  total_tokens: number
  avg_cost_per_run: number
}

// ── Model Comparison ─────────────────────────────────────────

export interface ModelComparisonItem {
  model: string
  run_count: number
  success_rate: number
  avg_duration_ms: number | null
  avg_tokens: number
  avg_cost: number
  total_cost: number
}

export interface ModelComparisonData {
  period_days: number
  models: ModelComparisonItem[]
}

// ── Agent Analytics ──────────────────────────────────────────

export interface DailyMetricItem {
  date: string
  value: number
}

export interface RecentErrorItem {
  run_id: string
  error_message: string
  error_category: string
  created_at: string
}

export interface DailyOutcomeItem {
  date: string
  succeeded: number
  /** Errors and time-outs. */
  failed: number
  /** Cancelled, or not finished yet. */
  other: number
  cost: number
}

/** An agent's own runs — not eval runs, not runs as a step of another agent
 * (counted apart): the same runs as its Overview. */
export interface AgentAnalyticsData {
  period_days: number
  /** Its managers see everyone's runs; others, their own. */
  scope: 'everyone' | 'yours'
  total_runs: number
  succeeded: number
  failed: number
  /** Of the finished runs; null when none finished. */
  success_rate: number | null
  avg_duration_ms: number | null
  median_duration_ms: number | null
  p95_duration_ms: number | null
  total_cost: number
  eval_runs: number
  step_runs: number
  daily: DailyOutcomeItem[]
  daily_runs: DailyRunItem[]
  daily_success_rate: { date: string, value: number | null }[]
  daily_cost: DailyMetricItem[]
  recent_errors: RecentErrorItem[]
  model_usage: ModelUsageItem[]
}

// ── Scheduled vs Manual ─────────────────────────────────────

export interface TriggerTypeStats {
  run_count: number
  success_rate: number
  avg_duration_ms: number | null
  total_cost: number
}

export interface ScheduledVsManualData {
  period_days: number
  scheduled: TriggerTypeStats
  manual: TriggerTypeStats
}
