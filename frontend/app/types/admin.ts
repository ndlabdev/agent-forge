export interface ConfirmAction {
  title: string
  description: string
  confirmLabel: string
  confirmColor: 'error' | 'primary' | 'success' | 'warning'
  onConfirm: () => Promise<void>
}

export interface AdminUserOut {
  id: string
  email: string
  name: string | null
  tier: string
  credits: number
  is_active: boolean
  is_admin: boolean
  is_verified: boolean
  has_password: boolean
  oauth_provider: string | null
  oauth_providers: string[]
  total_agents: number
  total_runs: number
  created_at: string
  last_login_at: string | null
}

export type UserSortField = 'email' | 'name' | 'tier' | 'credits' | 'total_agents' | 'total_runs' | 'created_at' | 'last_login_at'
export type SortOrder = 'asc' | 'desc'

export interface PaginationMeta {
  page: number
  limit: number
  total: number
  total_pages: number
}

export interface AdminUserListParams {
  search?: string
  tier?: string
  is_active?: boolean
  is_admin?: boolean
  is_verified?: boolean
  oauth_provider?: string
  credits_min?: number
  credits_max?: number
  created_from?: string
  created_to?: string
  last_login_from?: string
  last_login_to?: string
  has_login?: boolean
  sort_by?: UserSortField
  sort_order?: SortOrder
  page?: number
  limit?: number
}

export interface AdminUserDetail extends AdminUserOut {
  email_notifications: boolean
  email_digest: string
  stripe_customer_id: string | null
  subscription_status: string | null
}

export interface AdminUserUpdate {
  tier?: string
  credits?: number
  is_active?: boolean
  is_admin?: boolean
  is_verified?: boolean
}

export interface AdminOrgOut {
  id: string
  name: string
  slug: string
  tier: string
  credits: number
  is_active: boolean
  owner_email: string | null
  member_count: number
  created_at: string
}

export interface AdminOrgDetail extends AdminOrgOut {
  owner_id: string
  stripe_customer_id: string | null
  subscription_status: string | null
  updated_at: string | null
}

export interface AdminOrgUpdate {
  tier?: string
  credits?: number
  is_active?: boolean
}

export type OrgSortField = 'name' | 'tier' | 'credits' | 'member_count' | 'created_at'

export interface AdminOrgListParams {
  search?: string
  is_active?: boolean
  tier?: string
  owner_email?: string
  credits_min?: number
  credits_max?: number
  members_min?: number
  members_max?: number
  created_from?: string
  created_to?: string
  sort_by?: OrgSortField
  sort_order?: SortOrder
  page?: number
  limit?: number
}

export interface AdminOverview {
  total_users: number
  active_users_24h: number
  active_users_24h_change: number | null
  new_users_7d: number
  new_users_7d_change: number | null
  total_agents: number
  total_orgs: number
  total_runs_today: number
  total_runs_today_change: number | null
  credits_consumed_today: number
  credits_consumed_today_change: number | null
  revenue_today: number
  revenue_today_change: number | null
  error_rate_today: number
}

export interface GrowthPoint {
  date: string
  count: number
}

export interface AdminGrowthData {
  users: GrowthPoint[]
  runs: GrowthPoint[]
  agents: GrowthPoint[]
}

export interface AdminRunOut {
  id: string
  agent_id: string
  agent_name: string | null
  status: string
  task: string | null
  model_used: string | null
  total_tokens: number
  total_cost: number
  credits_used: number
  duration_ms: number | null
  owner_email: string
  created_at: string
}

export interface AdminRunDetail extends AdminRunOut {
  user_id: string
  result: string | null
  error_message: string | null
  steps: unknown[]
  started_at: string | null
  completed_at: string | null
}

export type RunSortField = 'status' | 'model_used' | 'total_tokens' | 'total_cost' | 'credits_used' | 'duration_ms' | 'created_at'

export interface AdminRunListParams {
  search?: string
  status?: string
  model?: string
  user_id?: string
  agent_id?: string
  owner_email?: string
  credits_min?: number
  credits_max?: number
  created_from?: string
  created_to?: string
  sort_by?: RunSortField
  sort_order?: SortOrder
  page?: number
  limit?: number
}

export interface AdminAgentOut {
  id: string
  name: string
  description: string | null
  model_preference: string
  is_active: boolean
  is_public: boolean
  total_runs: number
  success_rate: number
  clone_count: number
  owner_email: string
  user_id: string
  created_at: string
}

export interface AdminAgentDetail extends AdminAgentOut {
  system_prompt: string
  tools: string[]
  max_steps: number
  max_budget: number
  version: number
  updated_at: string | null
}

export interface AdminAgentUpdate {
  is_active?: boolean
  is_public?: boolean
}

export type AgentSortField = 'name' | 'model_preference' | 'total_runs' | 'success_rate' | 'clone_count' | 'created_at'

export interface AdminAgentListParams {
  search?: string
  is_active?: boolean
  is_public?: boolean
  model_preference?: string
  user_id?: string
  owner_email?: string
  runs_min?: number
  runs_max?: number
  created_from?: string
  created_to?: string
  sort_by?: AgentSortField
  sort_order?: SortOrder
  page?: number
  limit?: number
}

export interface CreditAdjustment {
  user_id?: string
  org_id?: string
  amount: number
  reason: string
}

export interface AdminTransactionOut {
  id: string
  user_id: string | null
  org_id: string | null
  user_email: string | null
  user_name: string | null
  user_avatar_url: string | null
  org_name: string | null
  type: string
  amount: number
  balance_after: number
  description: string | null
  created_at: string
}

export interface AdminTransactionListParams {
  page?: number
  limit?: number
  user_id?: string
  org_id?: string
  type?: string
}

export interface AdminUserEventOut {
  id: string
  user_id: string
  user_email: string
  action: string
  ip_address: string | null
  user_agent: string | null
  created_at: string
}

export interface AdminAuditLogOut {
  id: string
  admin_id: string
  admin_email: string | null
  action: string
  target_type: string
  target_id: string
  changes: string | null
  ip_address: string | null
  created_at: string
}

// ── Tools ─────────────────────────────────────────────────

export interface AdminToolOut {
  id: string
  name: string
  display_name: string
  description: string
  input_schema: Record<string, unknown>
  category: string
  is_active: boolean
  config: Record<string, unknown>
  sort_order: number
  created_at: string
  updated_at: string
}

export interface AdminToolUpdate {
  display_name?: string
  description?: string
  input_schema?: Record<string, unknown>
  category?: string
  is_active?: boolean
  config?: Record<string, unknown>
  sort_order?: number
}

export type ToolSortField = 'name' | 'category' | 'is_active' | 'sort_order' | 'created_at'

export interface AdminToolListParams {
  search?: string
  category?: string
  is_active?: boolean
  sort_by?: ToolSortField
  sort_order?: SortOrder
  page?: number
  limit?: number
}
