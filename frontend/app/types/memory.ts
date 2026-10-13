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
  meta: { next_cursor: string | null, total: number }
}
