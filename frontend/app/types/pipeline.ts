/** "Only run this step when…" — otherwise it is skipped and the run goes on. */
export type WhenOperator = 'is' | 'is_not' | 'contains' | 'not_contains' | 'has_result' | 'no_result'

export interface WhenDef {
  /** A reference to a step above, without braces: step:<id>.result, step:<id>.output.<field>, step:<id>.<n>.result. */
  source: string
  operator: WhenOperator
  value: string
}

export interface ParallelBranch {
  agent_id: string
  agent_name?: string
  /** The fields of the agent's structured answer, if it has an output schema. */
  output_fields?: string[]
  task_template: string
}

/** Pause the run until a person approves or rejects. */
export interface ApprovalStepDef {
  /** An optional question; left empty, the person is shown the latest result above. */
  message_template: string
  timeout_seconds: number
  /** The id of the step a rejection goes back to; missing → the run stops. An unanswered request always stops it. */
  on_reject?: string | null
  /** Steps saved before steps had ids. */
  on_reject_step?: number | null
}

/** One step of a multi-step agent (Agent.pipeline), as the API returns it. */
export interface PipelineStepDef {
  /** Fixed for the life of the step: what other steps name it by. */
  id?: string
  name?: string | null
  step_number: number
  step_type: 'agent' | 'parallel' | 'approval'
  agent_id?: string
  agent_name?: string
  output_fields?: string[]
  task_template?: string
  on_error?: 'stop' | 'continue'
  /** Run the step as Deep Research (the result is the report). */
  research?: { depth: 'quick' | 'standard' | 'deep' } | null
  branches?: ParallelBranch[]
  approval?: ApprovalStepDef
  when?: WhenDef | null
}

// ── The same steps while they are being edited ──
// Their texts are in the stored form (steps named by id); utils/pipelineRefs.ts
// shows them with the numbers the steps have at that moment.

interface EditorStepBase {
  id: string
  name: string
  when: WhenDef | null
}

export interface EditorAgentStep extends EditorStepBase {
  step_type: 'agent'
  agent_id: string
  task_template: string
  on_error: 'stop' | 'continue'
  research: { depth: 'quick' | 'standard' | 'deep' } | null
}

export interface EditorParallelStep extends EditorStepBase {
  step_type: 'parallel'
  on_error: 'stop' | 'continue'
  branches: { agent_id: string, task_template: string }[]
}

export interface EditorApprovalStep extends EditorStepBase {
  step_type: 'approval'
  approval: { message_template: string, timeout_seconds: number, on_reject: string | null }
}

export type EditorStep = EditorAgentStep | EditorParallelStep | EditorApprovalStep

/** What the editor knows about an agent a step can run. */
export interface StepAgentInfo {
  name: string
  /** The fields of its structured answer, when it has an output schema. */
  fields: string[]
}

/** What an agent with steps is saved from. */
export interface AgentStepsData {
  name: string
  description: string
  is_public: boolean
  steps: EditorStep[]
  /** Making one: the organization's (its steps then run the organization's agents). */
  org_agent?: boolean
}
