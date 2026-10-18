export type ApprovalStatus = 'pending' | 'approved' | 'rejected' | 'expired'

export interface ApprovalRequest {
  id: string
  run_id: string
  agent_id: string
  step: number
  tool_name: string
  tool_input: Record<string, unknown>
  status: ApprovalStatus
  decided_by: string | null
  decided_at: string | null
  timeout_seconds: number
  created_at: string
  /** The run is of someone who only uses the agent: its managers decide. */
  for_managers?: boolean
  /** Whether you may decide it. */
  can_decide?: boolean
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
