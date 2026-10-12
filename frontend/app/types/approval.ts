export type ApprovalStatus = 'pending' | 'approved' | 'rejected' | 'expired'

export interface ApprovalRequest {
  id: string
  /** An agent run's tool call (run_id, agent_id), or … */
  run_id: string | null
  /** … an approval step of a workflow run: tool_input = { message, workflow_id, workflow_name }. */
  workflow_run_id?: string | null
  agent_id: string | null
  step: number
  tool_name: string
  tool_input: Record<string, unknown>
  status: ApprovalStatus
  decided_by: string | null
  decided_at: string | null
  timeout_seconds: number
  created_at: string
}

/** One approval with the context needed to decide it (GET /approvals/:id). */
export interface ApprovalDetail extends ApprovalRequest {
  agent_name: string | null
  run_task: string | null
  run_status: string | null
  expires_at: string
}

export interface ApprovalConfig {
  enabled: boolean
  tools: string[]
  timeout_seconds: number
}
