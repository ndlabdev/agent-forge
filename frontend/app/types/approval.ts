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
}

export interface ApprovalConfig {
  enabled: boolean
  tools: string[]
  timeout_seconds: number
}
