import type { WorkflowStepDef } from '~/types/workflow'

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
  email_report_frequency: string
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

export interface AdminRunAttachment {
  filename?: string
  content_type?: string
  size?: number
}

export interface AdminRunDetail extends AdminRunOut {
  user_id: string
  result: string | null
  error_message: string | null
  steps: unknown[]
  parent_run_id: string | null
  root_run_id: string | null
  depth: number
  attachments: AdminRunAttachment[] | null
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

// ── AI Models ─────────────────────────────────────────
export interface AdminAIModelOut {
  id: string
  model_id: string
  display_name: string
  provider: string
  description: string | null
  input_price: number
  output_price: number
  cache_read_price: number | null
  cache_write_price: number | null
  credit_cost: number
  is_free_tier: boolean
  context_window: number
  max_output_tokens: number
  supports_tools: boolean
  supports_vision: boolean
  supports_streaming: boolean
  icon: string
  color: string
  is_active: boolean
  needs_pricing: boolean
  sort_order: number
  created_at: string
  updated_at: string
}
export interface AdminAIModelCreate { model_id: string, display_name: string, provider: string, description?: string, input_price: number, output_price: number, cache_read_price?: number, cache_write_price?: number, credit_cost: number, is_free_tier?: boolean, context_window?: number, max_output_tokens?: number, supports_tools?: boolean, supports_vision?: boolean, supports_streaming?: boolean, icon?: string, color?: string, is_active?: boolean, sort_order?: number }
export interface AdminAIModelUpdate { display_name?: string, description?: string, input_price?: number, output_price?: number, cache_read_price?: number, cache_write_price?: number, credit_cost?: number, is_free_tier?: boolean, context_window?: number, max_output_tokens?: number, supports_tools?: boolean, supports_vision?: boolean, supports_streaming?: boolean, icon?: string, color?: string, is_active?: boolean, needs_pricing?: boolean, sort_order?: number }
export type AIModelSortField = 'model_id' | 'provider' | 'credit_cost' | 'is_active' | 'sort_order' | 'created_at'
export interface AdminAIModelListParams { search?: string, provider?: string, is_active?: boolean, sort_by?: AIModelSortField, sort_order?: SortOrder, page?: number, limit?: number }

// ── Workflows ─────────────────────────────────────────
export interface AdminWorkflowOut { id: string, name: string, description: string | null, is_active: boolean, step_count: number, owner_email: string, user_id: string, created_at: string }
export type WorkflowSortField = 'name' | 'step_count' | 'created_at'
export interface AdminWorkflowListParams { search?: string, is_active?: boolean, owner_email?: string, created_from?: string, created_to?: string, sort_by?: WorkflowSortField, sort_order?: SortOrder, page?: number, limit?: number }
export interface AdminWorkflowDetail extends AdminWorkflowOut { total_runs: number, steps: WorkflowStepDef[], updated_at: string | null }
export interface AdminWorkflowUpdate { is_active?: boolean }

// ── Workflow Runs ─────────────────────────────────────
export interface AdminWorkflowRunOut { id: string, workflow_id: string, workflow_name: string | null, status: string, current_step: number, total_steps: number, total_credits_used: number, total_cost: number, duration_ms: number | null, owner_email: string | null, created_at: string }
export interface AdminWorkflowRunChild { id: string, agent_id: string, agent_name: string | null, status: string, credits_used: number, total_cost: number }
export interface AdminWorkflowRunDetail extends AdminWorkflowRunOut { input: string | null, result: string | null, error_message: string | null, started_at: string | null, completed_at: string | null, child_runs: AdminWorkflowRunChild[] }
export type WorkflowRunSortField = 'status' | 'total_cost' | 'total_credits_used' | 'duration_ms' | 'created_at'
export interface AdminWorkflowRunListParams { status?: string, workflow_id?: string, owner_email?: string, sort_by?: WorkflowRunSortField, sort_order?: SortOrder, page?: number, limit?: number }

// ── Knowledge Bases ───────────────────────────────────
export interface AdminKBOut { id: string, name: string, description: string | null, is_active: boolean, total_documents: number, total_size_bytes: number, owner_email: string, user_id: string, created_at: string }
export type KBSortField = 'name' | 'document_count' | 'created_at'
export interface AdminKBListParams { search?: string, is_active?: boolean, owner_email?: string, created_from?: string, created_to?: string, sort_by?: KBSortField, sort_order?: SortOrder, page?: number, limit?: number }
export interface AdminKBDetail extends AdminKBOut { org_id: string | null, updated_at: string | null }
export interface AdminKBUpdate { is_active?: boolean }

// ── Marketplace (Reviews) ─────────────────────────────
export interface AdminReviewOut { id: string, agent_id: string, agent_name: string, user_id: string, user_email: string, rating: number, comment: string | null, created_at: string }
export type ReviewSortField = 'rating' | 'created_at'
export interface AdminReviewListParams { search?: string, rating?: number, agent_id?: string, user_id?: string, sort_by?: ReviewSortField, sort_order?: SortOrder, page?: number, limit?: number }
export interface AdminReviewDetail extends AdminReviewOut { is_edited: boolean, updated_at: string | null }

// ── Custom Tools ──────────────────────────────────────
export interface AdminCustomToolOut { id: string, name: string, display_name: string, description: string, http_method: string, auth_type: string | null, is_active: boolean, owner_email: string, user_id: string, created_at: string }
export type CustomToolSortField = 'name' | 'created_at'
export interface AdminCustomToolListParams { search?: string, is_active?: boolean, auth_type?: string, owner_email?: string, created_from?: string, created_to?: string, sort_by?: CustomToolSortField, sort_order?: SortOrder, page?: number, limit?: number }
export interface AdminCustomToolDetail extends AdminCustomToolOut { input_schema: Record<string, unknown>, url_template: string, headers_template: Record<string, unknown>, body_template: Record<string, unknown> | null, query_params_template: Record<string, unknown> | null, timeout_seconds: number, updated_at: string | null }
export interface AdminCustomToolUpdate { is_active?: boolean }

// ── MCP Servers ───────────────────────────────────────
export interface AdminMcpServerOut { id: string, name: string, url: string, transport: string, is_active: boolean, tool_count: number, owner_email: string, user_id: string, created_at: string }
export type McpServerSortField = 'name' | 'tool_count' | 'created_at'
export interface AdminMcpServerListParams { search?: string, owner_email?: string, created_from?: string, created_to?: string, sort_by?: McpServerSortField, sort_order?: SortOrder, page?: number, limit?: number }
export interface AdminMcpServerDetail extends AdminMcpServerOut { auth_type: string | null, last_discovered_at: string | null, last_error: string | null, updated_at: string | null }

// ── Schedules ─────────────────────────────────────────
export interface AdminScheduleOut { id: string, agent_id: string, agent_name: string | null, cron_expression: string, task_description: string, timezone: string, is_active: boolean, next_run_at: string | null, last_run_at: string | null, total_runs: number, owner_email: string, user_id: string, created_at: string }
export type ScheduleSortField = 'created_at' | 'next_run_at'
export interface AdminScheduleListParams { search?: string, is_active?: boolean, owner_email?: string, sort_by?: ScheduleSortField, sort_order?: SortOrder, page?: number, limit?: number }
export interface AdminScheduleDetail extends AdminScheduleOut { position: number, updated_at: string | null }

// ── Webhooks ──────────────────────────────────────────
export interface AdminWebhookOut { id: string, agent_id: string, agent_name: string | null, is_active: boolean, total_triggers: number, last_triggered_at: string | null, recent_failures: number, owner_email: string, user_id: string, created_at: string }
export type WebhookSortField = 'created_at'
export interface AdminWebhookListParams { search?: string, is_active?: boolean, owner_email?: string, sort_by?: WebhookSortField, sort_order?: SortOrder, page?: number, limit?: number }
export interface AdminWebhookDetail extends AdminWebhookOut { callback_url: string | null, callback_secret_hint: string | null, events: string[], last_callback_at: string | null, updated_at: string | null }

// ── A/B Tests ─────────────────────────────────────────
export interface AdminABTestOut { id: string, agent_id: string, agent_name: string, name: string, status: string, variant_count: number, owner_email: string, created_at: string }
export type ABTestSortField = 'status' | 'created_at'
export interface AdminABTestListParams { search?: string, status?: string, owner_email?: string, sort_by?: ABTestSortField, sort_order?: SortOrder, page?: number, limit?: number }
export interface AdminABTestVariantOut { id: string, name: string, system_prompt: string | null, model: string | null, avg_cost: number | null, avg_duration_ms: number | null, success_rate: number | null, total_runs: number }
export interface AdminABTestDetail extends AdminABTestOut { description: string | null, task_count: number, total_runs: number, completed_runs: number, error_message: string | null, started_at: string | null, completed_at: string | null, updated_at: string | null, variants: AdminABTestVariantOut[] }

// ── Fine-Tuning ───────────────────────────────────────
export interface AdminFineTuneJobOut { id: string, agent_id: string, agent_name: string, status: string, base_model: string, owner_email: string, created_at: string }
export type FineTuneJobSortField = 'status' | 'created_at'
export interface AdminFineTuneJobListParams { search?: string, status?: string, owner_email?: string, sort_by?: FineTuneJobSortField, sort_order?: SortOrder, page?: number, limit?: number }
export interface AdminFineTuneJobDetail extends AdminFineTuneJobOut { trained_tokens: number | null, run_count: number, error_message: string | null, dataset_id: string | null, dataset_name: string | null, openai_job_id: string | null, openai_model_id: string | null, epochs: number, training_file_id: string | null, started_at: string | null, completed_at: string | null, updated_at: string | null }

// ── Alert Rules ───────────────────────────────────────
export interface AdminAlertRuleOut { id: string, name: string, metric: string, operator: string, threshold: number, window_minutes: number, is_active: boolean, last_triggered_at: string | null, owner_email: string, user_id: string, created_at: string }
export type AlertRuleSortField = 'name' | 'created_at'
export interface AdminAlertRuleListParams { search?: string, is_active?: boolean, metric?: string, owner_email?: string, sort_by?: AlertRuleSortField, sort_order?: SortOrder, page?: number, limit?: number }
export interface AdminAlertRuleDetail extends AdminAlertRuleOut { agent_id: string | null, agent_name: string | null, cooldown_minutes: number, channel_in_app: boolean, channel_email: boolean, updated_at: string | null }

// ── Platform API Keys ─────────────────────────────────
export interface AdminPlatformKeyOut { id: string, name: string, key_prefix: string, scopes: string[], is_active: boolean, last_used_at: string | null, owner_email: string, user_id: string, created_at: string }
export type PlatformKeySortField = 'name' | 'last_used_at' | 'created_at'
export interface AdminPlatformKeyListParams { search?: string, is_active?: boolean, owner_email?: string, sort_by?: PlatformKeySortField, sort_order?: SortOrder, page?: number, limit?: number }
export interface AdminPlatformKeyDetail extends AdminPlatformKeyOut { request_count: number, error_count: number, expires_at: string | null }

// ── Chat Sessions ─────────────────────────────────────
export interface AdminChatSessionOut {
  id: string
  agent_id: string
  agent_name: string | null
  user_id: string
  user_email: string | null
  title: string
  message_count: number
  total_tokens: number
  total_cost: number
  last_message_at: string | null
  created_at: string
  updated_at: string
}
export type ChatSessionSortField = 'title' | 'message_count' | 'total_tokens' | 'total_cost' | 'last_message_at' | 'created_at' | 'updated_at'
export interface AdminChatSessionListParams {
  search?: string
  user_id?: string
  agent_id?: string
  created_from?: string
  created_to?: string
  sort_by?: ChatSessionSortField
  sort_order?: SortOrder
  page?: number
  limit?: number
}
export interface AdminChatMessage {
  id: string
  sequence: number
  role: string
  content: string
  run_id: string | null
  tokens: number
  cost: number
  error: string | null
  created_at: string
}
export interface AdminChatSessionDetail extends AdminChatSessionOut {
  messages: AdminChatMessage[]
}
