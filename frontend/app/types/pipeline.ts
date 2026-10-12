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

/** Pause the run until a person approves or rejects. */
export interface ApprovalStepDef {
  message_template: string
  timeout_seconds: number
  /** Where a rejection continues; null → the run stops. An unanswered request always stops it. */
  on_reject_step?: number | null
}

/** One step of a multi-step agent (Agent.pipeline). */
export interface PipelineStepDef {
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
