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
  /** Rows that finished with nothing in their answer. */
  empty_count?: number
  /** Rows left out: empty in the columns the task uses (kept, never run). */
  skipped_count?: number
  /** Credits taken for its rows so far (0 for an agent with steps: see its runs). */
  charged_credits?: number
  concurrency: number
  /** Table mode: the template its tasks were made from, and the table's columns. */
  task_template?: string | null
  columns?: string[] | null
  created_at: string
  completed_at: string | null
}

export type BatchItemStatus = 'pending' | 'running' | 'success' | 'error' | 'timeout' | 'cancelled' | 'skipped'

export interface BatchRunItem {
  id: string
  batch_id: string
  run_id: string | null
  position: number
  task: string
  status: BatchItemStatus
  attempt?: number
  /** Table mode: the row the task was made from. */
  data?: Record<string, string> | null
  error: string | null
  /** The first few hundred characters; the whole result is on the run's page and in an export. */
  result: string | null
  /** It finished, but its answer is empty: "Nothing found". */
  empty?: boolean
  /** An agent with an output schema: its answer's top-level fields (values cut short). */
  output?: Record<string, string | number | boolean | null> | null
  created_at: string
}

/** Either a list of tasks, or a table: a template and the rows it is filled in from. */
export type BatchRunCreate
  = | { tasks: string[], concurrency?: number }
    | { template: string, columns: string[], rows: (string | null)[][], concurrency?: number }

export interface BatchRunEstimate {
  total_tasks: number
  credit_cost_per_task: number
  /** A row's expected credits, a fraction: a list comes to the next whole credit of their sum. */
  credits_per_row: number
  /** What a row costs on top of its model use; null: not priced by use (an agent with steps, your own key). */
  row_credits: number | null
  /** The model use one credit covers, in dollars. */
  credit_value_usd: number
  total_credits: number
  model: string
  has_byok: boolean
}
