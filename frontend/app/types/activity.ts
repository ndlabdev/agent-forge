/** Insights › Activity (docs/ACTIVITY_PLAN.md): GET /activity. */

export type ActivityKind = 'agents' | 'knowledge' | 'tools' | 'automations' | 'access' | 'team'

export interface ActivityItem {
  id: string
  event_type: string
  kind: ActivityKind
  actor_id: string
  actor_name: string | null
  actor_avatar: string | null
  target_type: string
  target_id: string | null
  target_name: string | null
  agent_id: string | null
  summary: string
  metadata: Record<string, unknown>
  created_at: string
}

/** Runs and failed runs on one of the viewer's days. */
export interface ActivityDay {
  date: string
  runs: number
  failed: number
  succeeded: number
}

export interface ActivityPage {
  items: ActivityItem[]
  next_cursor: string | null
  window: { start: string, end: string, tz: string }
  space: { org_id: string | null, org_name: string | null, sees_access: boolean, everyone: boolean }
  /** On the first page only. */
  days?: ActivityDay[]
  summary?: ActivitySummary
}

/** Something that needs a look, as it stands now. */
export type ActivityAttention
  = | { kind: 'failing_agent', agent_id: string, name: string, runs: number, since: string, reason: string | null }
    | { kind: 'documents_failed', kb_id: string, name: string, count: number }
    | { kind: 'schedule_paused', schedule_id: string, name: string | null, cron: string, why: 'failures' | 'access', agent_id: string, agent: string }
    | { kind: 'callback_paused', webhook_id: string, agent_id: string, agent: string }

/** The period at a glance: the filters but the kind applied. */
export interface ActivitySummary {
  changes: number
  things: number
  by_kind: Partial<Record<ActivityKind, number>>
  /** In an organization: who made them, most first. */
  people: { id: string, name: string | null, changes: number }[] | null
  attention: ActivityAttention[]
}

export interface ActivityFilter {
  period: 7 | 30 | 90
  kind?: ActivityKind
  agent?: string
  person?: string
}
