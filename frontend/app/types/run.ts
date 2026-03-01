export type RunStatus = 'pending' | 'running' | 'success' | 'error' | 'timeout'

export interface ToolCall {
  id: string
  name: string
  input: Record<string, unknown>
  result: string
  is_error: boolean
}

export interface ExecutionStep {
  step: number
  model: string
  stop_reason: string
  tokens: number
  output: string
  tool_calls: ToolCall[]
}

export interface RunOut {
  id: string
  agent_id: string
  agent_name: string | null
  status: RunStatus
  task: string
  result: string | null
  error_message: string | null
  steps: ExecutionStep[] | null
  total_tokens: number | null
  total_cost: number | null
  credits_used: number | null
  model_used: string | null
  duration_ms: number | null
  created_at: string
  completed_at: string | null
}

export interface RunFilters {
  status?: string
  agent?: string
  model?: string
  datePreset?: string
}

export type RunEventType = 'status_change' | 'step_start' | 'tool_call' | 'tool_result' | 'done'

export interface RunEvent {
  event: RunEventType
  data: Record<string, unknown>
}
