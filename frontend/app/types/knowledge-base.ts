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
}

export interface KBDocumentOut {
  id: string
  kb_id: string
  user_id: string
  filename: string
  content_type: string
  size_bytes: number
  chunk_count: number
  status: string
  error_message: string | null
  created_at: string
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
