export type ScheduleSkipReason = 'credits' | 'concurrency' | 'still_running' | 'late'

export interface ScheduleOut {
  id: string
  agent_id: string
  /** Who made it (an organization's owner also sees members' schedules). */
  user_id?: string | null
  name?: string | null
  cron_expression: string
  task_description: string
  timezone: string
  is_active: boolean
  position: number
  next_run_at: string | null
  last_run_at: string | null
  total_runs: number
  created_at: string
  updated_at: string
  /** How its latest run ended, and failed runs in a row (5 pause it). */
  last_run_id?: string | null
  last_status?: string | null
  consecutive_failures?: number
  /** Paused by the system, and why. */
  paused_reason?: 'failures' | 'access_lost' | 'agent_deleted' | null
  paused_detail?: string | null
  /** Times it came due and didn't run. */
  skipped_count?: number
  last_skipped_at?: string | null
  last_skip_reason?: ScheduleSkipReason | null
  deliver?: 'in_app' | 'email'
  deliver_on?: 'always' | 'failure'
  /** Someone else's schedule (an organization's owner sees members'): who. */
  owner_name?: string | null
}

export interface SchedulePreview {
  /** ISO times, in the schedule's time zone and in UTC. */
  next_runs: { local: string, utc: string }[]
  task: string
}

export type ScheduleDelivery = 'in_app' | 'email'

export interface ScheduleCreate {
  cron_expression: string
  task_description: string
  timezone: string
  name?: string | null
  deliver?: ScheduleDelivery
  deliver_on?: 'always' | 'failure'
  /** Preview only: an existing schedule (fills {{last_run_date}}). */
  schedule_id?: string
}

export interface ScheduleUpdate {
  cron_expression?: string
  task_description?: string
  timezone?: string
  name?: string | null
  deliver?: ScheduleDelivery
  deliver_on?: 'always' | 'failure'
}

export interface ScheduleListResponse {
  status: string
  data: ScheduleOut[]
  meta: { total: number, page: number, limit: number }
}
