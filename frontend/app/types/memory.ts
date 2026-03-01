export interface AgentMemory {
  id: string
  agent_id: string
  run_id: string | null
  content: string
  memory_type: string
  created_at: string
}

export interface MemoryListResponse {
  data: AgentMemory[]
  total: number
}
