export interface BatchRun {
  id: string
  agent_id: string
  /** stopped: ended early with tasks still pending (see stop_reason). */
  status: 'pending' | 'running' | 'completed' | 'cancelled' | 'stopped'
  stop_reason?: 'insufficient_credits' | 'agent_unavailable' | 'account_inactive' | null
  total_count: number
  completed_count: number
  failed_count: number
  cancelled_count: number
  concurrency: number
  created_at: string
  completed_at: string | null
}

export type BatchItemStatus = 'pending' | 'running' | 'success' | 'error' | 'timeout' | 'cancelled'

export interface BatchRunItem {
  id: string
  batch_id: string
  run_id: string | null
  position: number
  task: string
  status: BatchItemStatus
  error: string | null
  result: string | null
  created_at: string
}

export interface BatchRunDetail extends BatchRun {
  items: BatchRunItem[]
}

export interface BatchRunCreate {
  tasks: string[]
  concurrency?: number
}

export interface BatchRunEstimate {
  total_tasks: number
  credit_cost_per_task: number
  total_credits: number
  model: string
  has_byok: boolean
}
