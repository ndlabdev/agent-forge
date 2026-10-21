export interface PromptVariable {
  name: string
  required: boolean
  default: string | null
  description: string | null
}

export interface PromptTemplate {
  id: string
  user_id: string
  org_id: string | null
  name: string
  slug: string | null
  description: string | null
  category: string
  icon: string
  tags: string[]
  current_version: number
  is_public: boolean
  is_active: boolean
  clone_count: number
  use_count: number
  published_at: string | null
  created_at: string
  updated_at: string
  /** Whether you may change it: yours; an organization's, its owner and admins (everyone in it uses it). */
  can_manage?: boolean
  /** The list only: its organization's name, open drafts, live agents linked
   * to it, runs in the last 30 days, the live version's variables. */
  org_name?: string | null
  drafts?: number
  used_by?: number
  runs_30d?: number
  live_variables?: string[]
}

export interface PromptUsageAgent {
  id: string
  name: string
  /** null: follows the live version. */
  pinned_version: number | null
  runs_30d: number
  errors_30d: number
  can_manage: boolean
  organization: boolean
}

export interface PromptUsage {
  agents: PromptUsageAgent[]
  /** Agents linked to it that you may not use (counted, not named). */
  others: number
  by_version: { version: number | null, runs: number, errors: number }[]
  daily: { day: string, version: number | null, runs: number }[]
}

export interface PromptVersion {
  id: string
  template_id: string
  version: number
  content: string
  variables: PromptVariable[]
  estimated_tokens: number
  changelog: string | null
  status: PromptVersionStatus
  created_by: string | null
  created_at: string
}

/** draft: not used by any agent until released. released: live now, or was. */
export type PromptVersionStatus = 'draft' | 'released'

export interface PromptVersionSummary {
  id: string
  version: number
  status: PromptVersionStatus
  estimated_tokens: number
  changelog: string | null
  created_by: string | null
  created_at: string
}

export interface PromptTemplateDetail extends PromptTemplate {
  current: PromptVersion
}

export interface PromptTemplateCreate {
  name: string
  description?: string | null
  content: string
  variables: PromptVariable[]
  category?: string
  icon?: string
  tags?: string[]
  changelog?: string | null
  /** The organization's (its owner or an admin only). */
  share_with_org?: boolean
}

export interface PromptTemplateUpdate {
  name?: string
  description?: string | null
  category?: string
  icon?: string
  tags?: string[]
  is_active?: boolean
}

export interface PromptVersionCreate {
  content: string
  variables: PromptVariable[]
  changelog?: string | null
  /** true (default): live at once; false: a draft. */
  release?: boolean
}

export interface PromptRenderRequest {
  values: Record<string, string>
  version?: number
}

export interface PromptRelease {
  version: number
  /** The version that was live before — release it to undo. */
  previous_version: number
  agents_told: number
}

export interface PromptRenderResult {
  rendered: string
  version: number
  estimated_tokens: number
}

export interface MarketplacePrompt {
  id: string
  name: string
  slug: string
  description: string | null
  category: string
  icon: string
  tags: string[]
  current_version: number
  clone_count: number
  use_count: number
  creator_name: string
  /** The viewer published it. */
  is_mine: boolean
  published_at: string | null
  created_at: string
  updated_at: string
}

export interface MarketplaceListMeta {
  next_cursor: string | null
  total: number | null
}
