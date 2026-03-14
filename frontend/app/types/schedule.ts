export interface ScheduleOut {
  id: string
  agent_id: string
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
}

export interface ScheduleCreate {
  cron_expression: string
  task_description: string
  timezone: string
}

export interface ScheduleUpdate {
  cron_expression?: string
  task_description?: string
  timezone?: string
}

export interface ScheduleListResponse {
  status: string
  data: ScheduleOut[]
  meta: { total: number, page: number, limit: number }
}
