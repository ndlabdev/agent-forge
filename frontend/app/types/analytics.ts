export interface ModelUsageItem {
  model: string
  run_count: number
}

export interface DailyRunItem {
  date: string
  run_count: number
}

export type AnalyticsPeriod = 7 | 30 | 90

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

// ── The Analytics page (GET /analytics/report, docs/ANALYTICS_PLAN.md §6) ──

export type ReportSource = 'manual' | 'chat' | 'schedule' | 'batch' | 'widget' | 'webhook' | 'api'
export type RunReason = 'time_limit' | 'provider_quota' | 'provider_busy' | 'model_rejected' | 'out_of_credits'
  | 'step_limit' | 'tools_unavailable' | 'other'

export interface ReportFilter {
  period?: 7 | 30 | 90
  /** A date range (YYYY-MM-DD, both included) instead of a period. */
  start?: string
  end?: string
  agent?: string
  source?: ReportSource
}

export interface ReportData {
  space: { org_id: string | null, name: string | null, everyone: boolean }
  range: { start: string, end: string, days: number }
  filters: { agent_id: string | null, source: string | null }
  kpis: {
    runs: number
    succeeded: number
    failed: number
    other: number
    /** Of finished runs; null when none finished. */
    failure_rate: number | null
    /** By the ledger; "runs": only these runs' charges (an agent or source filter). */
    credits: number
    credits_scope: 'all' | 'runs'
    provider_cost: number
    tokens: number
    /** Time worked — less any wait for a person to approve. */
    median_ms: number | null
    p95_ms: number | null
    eval_runs: number
    previous: { runs: number, failed: number, credits: number }
  }
  daily: {
    date: string
    succeeded: number
    failed: number
    other: number
    credits: number
    failure_rate: number | null
    median_ms: number | null
  }[]
  by_agent: { total: number, top: { id: string, name: string, runs: number, failed: number, median_ms: number | null }[] }
  by_source: { source: ReportSource, runs: number, failed: number }[]
  by_model: { model: string, runs: number, failed: number, provider_cost: number }[]
  by_reason: { reason: RunReason, runs: number }[]
}
