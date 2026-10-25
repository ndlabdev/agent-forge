export interface KBOut {
  id: string
  user_id: string
  org_id: string | null
  name: string
  description: string | null
  total_documents: number
  total_size_bytes: number
  status: string
  is_active: boolean
  created_at: string
  updated_at: string
  /** Yours, or the organization's (backend core/org_scope). */
  scope?: 'personal' | 'org'
  /** Whether you may rename it, add or delete documents, delete it. */
  can_manage?: boolean
  /** On an agent: whether its runs read it (one of another scope, attached before, isn't). */
  in_use?: boolean
  /** total_documents counts ready ones; these, the others (backend KB1). */
  documents_processing?: number
  documents_failed?: number
  /** Live agents it is attached to. */
  used_by?: number
}

export interface KBDocumentOut {
  id: string
  kb_id: string
  user_id: string
  filename: string
  content_type: string
  size_bytes: number
  chunk_count: number
  status: 'pending' | 'processing' | 'ready' | 'error' | string
  error_message: string | null
  /** Why it failed, for the screen to pick an action (backend schemas/knowledge_base.py). */
  error_code?: KBErrorCode | null
  status_at?: string | null
  /** Pending or processing with no worker left on it: process it again. */
  stuck?: boolean
  created_at: string
}

export type KBErrorCode = 'file_missing' | 'temporary' | 'too_long' | 'unreadable' | 'no_text' | 'encoding' | 'daily_limit' | 'failed'

/** A passage as an agent searching the KB gets it. */
export interface KBSearchHit {
  doc_id: string
  filename: string
  index: number
  content: string
  context: string | null
  /** Reranker score 0–1; null when there was no reranker (distance decided). */
  relevance: number | null
  distance: number
  keyword_hit: boolean
  /** The question named its document. */
  named: boolean
}

export interface KBSearchResult {
  query: string
  results: KBSearchHit[]
  left_out: KBSearchHit[]
  candidates: number
  rerank: string | null
  latency_ms: number | null
}

export interface KBChunk {
  index: number
  content: string
  context: string | null
}

export interface KBChunksPage {
  document: KBDocumentOut
  embedding_models: string[]
  with_context: number
  total: number
  items: KBChunk[]
}

export interface KBAgents {
  agents: { id: string, name: string }[]
  others: number
}

export interface KBCreate {
  name: string
  description?: string | null
  /** The organization's (its owner or an admin only). */
  share_with_org?: boolean
}

export interface KBUpdate {
  name?: string
  description?: string | null
}

export interface AgentKBAssign {
  kb_ids: string[]
}

export interface KBFilters {
  search?: string
  sort?: 'created_at' | 'name' | 'total_documents' | 'total_size_bytes'
  order?: 'asc' | 'desc'
  has_documents?: boolean
}
