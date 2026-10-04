import type { RunStatus } from '~/types/run'

export type ConditionOperator
  = | 'contains'
    | 'not_contains'
    | 'equals'
    | 'not_equals'
    | 'regex_match'
    | 'is_empty'
    | 'is_not_empty'

export interface ConditionDef {
  source: string
  operator: ConditionOperator
  value: string
  then_step: number
  else_step: number
}

export interface ParallelBranch {
  agent_id: string
  agent_name?: string
  task_template: string
}

export interface WorkflowStepDef {
  step_number: number
  step_type: 'agent' | 'condition' | 'parallel'
  // Agent fields
  agent_id?: string
  agent_name?: string
  task_template?: string
  on_error?: 'stop' | 'skip'
  /** Run the step as Deep Research (the result is the report). */
  research?: { depth: 'quick' | 'standard' | 'deep' } | null
  // Condition fields
  condition?: ConditionDef
  // Parallel fields
  branches?: ParallelBranch[]
}

export interface WorkflowOut {
  id: string
  name: string
  description: string | null
  steps: WorkflowStepDef[]
  is_active: boolean
  total_runs: number
  created_at: string
  updated_at: string
}

export interface WorkflowRunOut {
  id: string
  workflow_id: string
  workflow_name: string | null
  input: string
  status: RunStatus
  current_step: number
  total_steps: number
  result: string | null
  error_message: string | null
  total_credits_used: number
  total_cost: number
  duration_ms: number | null
  started_at: string | null
  completed_at: string | null
  created_at: string
  child_runs?: import('~/types/run').RunOut[]
}

export interface WorkflowRunEvent {
  event: 'status_change' | 'step_start' | 'step_done' | 'done'
  data: Record<string, unknown>
}
