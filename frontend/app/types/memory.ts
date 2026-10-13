/** A note the owner wrote, or a run saved before 2026-10-13 (legacy, never used). */
export interface AgentMemory {
  id: string
  agent_id: string
  run_id: string | null
  content: string
  kind: 'note' | 'legacy'
  pinned: boolean
  created_at: string
  updated_at: string | null
  /** A saved run from before is deleted then. */
  expires_at: string | null
}

export type MemoryKind = AgentMemory['kind']

export interface MemoryListResponse {
  data: AgentMemory[]
  meta: { next_cursor: string | null, total: number, counts: Record<MemoryKind, number> }
}

// Limits — synced with backend/app/core/memory.py
export const NOTES_PER_AGENT = 200
export const NOTE_CHARS = 1000
export const PINNED_PER_AGENT = 5
