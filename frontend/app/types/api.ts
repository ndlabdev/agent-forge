export interface ApiResponse<T> {
  status: 'success'
  data: T
  meta?: { next_cursor?: string | null }
}

export interface UserOut {
  id: string
  email: string
  name: string | null
  tier: string
  credits: number
  is_verified: boolean
  created_at: string
}

export interface AgentOut {
  id: string
  name: string
  description: string | null
  system_prompt: string
  model_preference: string
  tools: string[]
  max_steps: number
  max_budget: number
  is_public: boolean
  total_runs: number
  success_rate: number
  created_at: string
  updated_at: string
}

export interface RunOut {
  id: string
  agent_id: string
  status: 'pending' | 'running' | 'success' | 'error' | 'timeout'
  task: string
  result: string | null
  error_message: string | null
  steps: object[] | null
  total_tokens: number | null
  total_cost: number | null
  credits_used: number | null
  model_used: string | null
  duration_ms: number | null
  created_at: string
  completed_at: string | null
}

export interface AuthTokens {
  access_token: string
  refresh_token: string
}
