/** A note the owner wrote, or a run saved before 2026-10-13 (legacy, never used). */
export interface AgentMemory {
  id: string
  agent_id: string
  run_id: string | null
  content: string
  kind: 'note' | 'legacy' | 'person'
  pinned: boolean
  subject_key: string | null
  subject_label: string | null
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

/** Someone the agent remembers things about. */
export interface RememberedPerson {
  subject_key: string
  subject_label: string | null
  facts: number
  last_used_at: string | null
  updated_at: string
  /** The person looking at the list. */
  is_you: boolean
  /** Whether you may read the facts (only your own; the organization's owner sees who, to forget on request). */
  can_read?: boolean
}

// Limits — synced with backend/app/core/memory.py
export const NOTES_PER_AGENT = 200
export const NOTE_CHARS = 1000
export const PINNED_PER_AGENT = 5
