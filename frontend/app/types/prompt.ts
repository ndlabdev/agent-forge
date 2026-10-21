/** text: one line; long_text: a block of text; choice: one of `options`. */
export type PromptVariableType = 'text' | 'long_text' | 'choice'

export interface PromptVariable {
  name: string
  required: boolean
  default: string | null
  description: string | null
  /** Saved before variable types: text. */
  type?: PromptVariableType
  options?: string[] | null
  /** A sample value for previews and as a hint when filling it in. */
  example?: string | null
}

export interface PromptTemplate {
  id: string
  user_id: string
  org_id: string | null
  name: string
  description: string | null
  category: string
  icon: string
  tags: string[]
  current_version: number
  is_active: boolean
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

export interface PromptTestScore {
  status: string
  passed: number
  failed: number
  total: number
  completed: number
}

/** The latest test of a version on one agent, and the agent's own (live) result it was compared with. */
export interface PromptTestResult {
  agent_id: string
  name: string
  eval_run_id: string
  suite_id: string
  result: PromptTestScore | null
  live: PromptTestScore | null
}

export interface PromptTestStarted {
  agent_id: string
  name: string
  status: 'started' | 'no_tests' | 'not_yours' | 'would_stop' | 'error'
  eval_run_id: string | null
  message: string | null
}
