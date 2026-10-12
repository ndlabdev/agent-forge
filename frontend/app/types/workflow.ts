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

/** Pause the workflow until a person approves or rejects. */
export interface ApprovalStepDef {
  message_template: string
  timeout_seconds: number
  /** Where a rejection continues; null → the workflow stops. An unanswered request always stops it. */
  on_reject_step?: number | null
}

export interface WorkflowStepDef {
  step_number: number
  step_type: 'agent' | 'condition' | 'parallel' | 'approval'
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
  // Approval fields
  approval?: ApprovalStepDef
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
  /** Run detail only: the runs its steps made, oldest first. */
  child_runs?: (import('~/types/run').RunOut & { agent_name?: string | null, workflow_step?: number | null })[]
  /** Run detail only: the steps this run follows (its own copy of the workflow's steps). */
  step_defs?: WorkflowStepDef[]
}

export interface WorkflowRunEvent {
  event: 'status_change' | 'step_start' | 'step_done' | 'approval_needed' | 'done'
  data: Record<string, unknown>
}
