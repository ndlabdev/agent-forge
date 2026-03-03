export interface AgentTemplateOut {
  id: string
  name: string
  description: string | null
  system_prompt: string
  model_preference: string
  tools: string[]
  max_steps: number
  max_budget: number
  category: string
  icon: string
}

export interface AgentTemplateListResponse {
  status: string
  data: AgentTemplateOut[]
}
