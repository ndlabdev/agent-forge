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

export interface AgentFilters {
  search?: string
  model?: string
  tool?: string
}

export interface AgentCreate {
  name: string
  description: string
  system_prompt: string
  model_preference: string
  tools: string[]
  max_steps: number
  max_budget: number
  is_public: boolean
}
