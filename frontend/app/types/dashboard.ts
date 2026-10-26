/** GET /dashboard/summary (docs/DASHBOARD_PLAN.md §7). */

export type AttentionKind = 'approvals' | 'failed_runs' | 'paused_schedules' | 'kb_documents' | 'mcp_servers'
  | 'alerts_fired' | 'webhook_callbacks' | 'low_credits'

export interface AttentionExample {
  id: string | null
  name: string
  count?: number | null
  detail?: string | null
  reason?: string | null
  at?: string | null
  /** The organization it belongs to; null: yours. */
  space?: string | null
}

export interface AttentionItem {
  kind: AttentionKind
  count: number
  examples: AttentionExample[]
  agents?: number | null
  threshold?: number | null
}

export interface DashboardRun {
  id: string
  agent_id: string
  agent_name: string
  task: string
  status: string
  created_at: string
  source: string
  duration_ms?: number | null
}

export interface DashboardSummary {
  space: { org_id: string | null, name: string | null, everyone: boolean }
  period_days: number
  attention: AttentionItem[]
  running: { working: number, waiting: number, runs: DashboardRun[] }
  upcoming: { id: string, agent_id: string, agent_name: string, task: string, next_run_at: string }[]
  numbers: {
    runs: number
    succeeded: number
    failed: number
    success_rate: number | null
    daily: { date: string, succeeded: number, failed: number, other: number }[]
    /** The period before, as long: to compare with. */
    previous: { runs: number, failed: number }
  }
  credits: {
    balance: number
    tier: string
    monthly: number
    used: number
    previous_used: number
    used_by: 'everyone' | 'you'
    can_top_up: boolean
  }
  recent_runs: DashboardRun[]
  getting_started: { agent: boolean, run: boolean, knowledge: boolean, automation: boolean }
}
