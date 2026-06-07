import { keepPreviousData } from '@tanstack/vue-query'
import type { ApiResponse, MessageResponse } from '~/types/api'
import type {
  AdminOverview,
  AdminGrowthData,
  AdminUserOut,
  AdminUserDetail,
  AdminUserUpdate,
  AdminUserListParams,
  AdminAgentOut,
  AdminAgentDetail,
  AdminAgentListParams,
  AdminAgentUpdate,
  PaginationMeta,
  AdminRunOut,
  AdminRunDetail,
  AdminRunListParams,
  AdminOrgOut,
  AdminOrgDetail,
  AdminOrgUpdate,
  AdminOrgListParams,
  CreditAdjustment,
  AdminTransactionOut,
  AdminTransactionListParams,
  AdminToolOut,
  AdminToolUpdate,
  AdminToolListParams,
  AdminAIModelOut,
  AdminAIModelCreate,
  AdminAIModelUpdate,
  AdminAIModelListParams,
  AdminWorkflowOut,
  AdminWorkflowDetail,
  AdminWorkflowListParams,
  AdminWorkflowUpdate,
  AdminWorkflowRunOut,
  AdminWorkflowRunDetail,
  AdminWorkflowRunListParams,
  AdminKBOut,
  AdminKBDetail,
  AdminKBListParams,
  AdminKBUpdate,
  AdminReviewOut,
  AdminReviewDetail,
  AdminReviewListParams,
  AdminCustomToolOut,
  AdminCustomToolDetail,
  AdminCustomToolListParams,
  AdminCustomToolUpdate,
  AdminMcpServerOut,
  AdminMcpServerDetail,
  AdminMcpServerListParams,
  AdminScheduleOut,
  AdminScheduleDetail,
  AdminScheduleListParams,
  AdminWebhookOut,
  AdminWebhookDetail,
  AdminWebhookListParams,
  AdminABTestOut,
  AdminABTestDetail,
  AdminABTestListParams,
  AdminFineTuneJobOut,
  AdminFineTuneJobDetail,
  AdminFineTuneJobListParams,
  AdminAlertRuleOut,
  AdminAlertRuleDetail,
  AdminAlertRuleListParams,
  AdminPlatformKeyOut,
  AdminPlatformKeyDetail,
  AdminPlatformKeyListParams,
  AdminChatSessionOut,
  AdminChatSessionDetail,
  AdminChatSessionListParams
} from '~/types/admin'
import { queryKeys } from '~/queries/keys'

// ── Analytics ────────────────────────────────────────────────

export function useAdminOverviewQuery() {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.admin.overview,
    queryFn: () => api<ApiResponse<AdminOverview>>('/admin/analytics/overview'),
    staleTime: 30_000
  })
}

export function useAdminGrowthQuery(days: MaybeRefOrGetter<number> = 30) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.growth(toValue(days))),
    queryFn: () =>
      api<ApiResponse<AdminGrowthData>>('/admin/analytics/growth', {
        params: { days: toValue(days) }
      })
  })
}

// ── Users ────────────────────────────────────────────────────

interface UserListResponse {
  status: string
  data: AdminUserOut[]
  meta: PaginationMeta
}

export function useAdminUsersQuery(params: MaybeRefOrGetter<AdminUserListParams> = {}, options?: { enabled?: MaybeRefOrGetter<boolean> }) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.users(toValue(params))),
    queryFn: () =>
      api<UserListResponse>('/admin/users', {
        params: {
          ...toValue(params)
        }
      }),
    staleTime: 30_000,
    placeholderData: keepPreviousData,
    ...(options?.enabled !== undefined ? { enabled: computed(() => toValue(options.enabled!)) } : {})
  })
}

export function useAdminUserDetailQuery(userId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.userDetail(toValue(userId))),
    queryFn: () =>
      api<ApiResponse<AdminUserDetail>>(`/admin/users/${toValue(userId)}`),
    staleTime: 30_000,
    enabled: computed(() => !!toValue(userId))
  })
}

export function useAdminUpdateUserMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ userId, data }: { userId: string, data: AdminUserUpdate }) =>
      api<ApiResponse<AdminUserOut>>(`/admin/users/${userId}`, {
        method: 'PATCH',
        body: data
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'users'] })
    }
  })
}

// ── Agents ───────────────────────────────────────────────────

interface AgentListResponse {
  status: string
  data: AdminAgentOut[]
  meta: PaginationMeta
}

export function useAdminAgentsQuery(params: MaybeRefOrGetter<AdminAgentListParams> = {}) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.agents(toValue(params))),
    queryFn: () =>
      api<AgentListResponse>('/admin/agents', {
        params: { ...toValue(params) }
      }),
    staleTime: 30_000,
    placeholderData: keepPreviousData
  })
}

export function useAdminAgentDetailQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.agentDetail(toValue(agentId))),
    queryFn: () =>
      api<ApiResponse<AdminAgentDetail>>(`/admin/agents/${toValue(agentId)}`),
    staleTime: 30_000,
    enabled: computed(() => !!toValue(agentId))
  })
}

export function useAdminModerateAgentMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ agentId, data }: { agentId: string, data: AdminAgentUpdate }) =>
      api<MessageResponse>(`/admin/agents/${agentId}`, {
        method: 'PATCH',
        body: data
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'agents'] })
    }
  })
}

// ── Runs ─────────────────────────────────────────────────────

interface RunListResponse {
  status: string
  data: AdminRunOut[]
  meta: PaginationMeta
}

export function useAdminRunsQuery(params: MaybeRefOrGetter<AdminRunListParams> = {}) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.runs(toValue(params))),
    queryFn: () =>
      api<RunListResponse>('/admin/runs', {
        params: { ...toValue(params) }
      }),
    staleTime: 30_000,
    placeholderData: keepPreviousData
  })
}

export function useAdminRunDetailQuery(runId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.runDetail(toValue(runId))),
    queryFn: () =>
      api<ApiResponse<AdminRunDetail>>(`/admin/runs/${toValue(runId)}`),
    staleTime: 30_000,
    enabled: computed(() => !!toValue(runId))
  })
}

// ── Orgs ─────────────────────────────────────────────────────

interface OrgListResponse {
  status: string
  data: AdminOrgOut[]
  meta: PaginationMeta
}

export function useAdminOrgsQuery(params: MaybeRefOrGetter<AdminOrgListParams> = {}, options?: { enabled?: MaybeRefOrGetter<boolean> }) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.orgs(toValue(params))),
    queryFn: () =>
      api<OrgListResponse>('/admin/orgs', {
        params: { ...toValue(params) }
      }),
    staleTime: 30_000,
    placeholderData: keepPreviousData,
    ...(options?.enabled !== undefined ? { enabled: computed(() => toValue(options.enabled!)) } : {})
  })
}

export function useAdminOrgDetailQuery(orgId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.orgDetail(toValue(orgId))),
    queryFn: () =>
      api<ApiResponse<AdminOrgDetail>>(`/admin/orgs/${toValue(orgId)}`),
    staleTime: 30_000,
    enabled: computed(() => !!toValue(orgId))
  })
}

export function useAdminModerateOrgMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ orgId, data }: { orgId: string, data: AdminOrgUpdate }) =>
      api<MessageResponse>(`/admin/orgs/${orgId}`, {
        method: 'PATCH',
        body: data
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'orgs'] })
    }
  })
}

// ── Billing ──────────────────────────────────────────────────

interface AdminTransactionListResponse {
  status: string
  data: AdminTransactionOut[]
  meta: PaginationMeta
}

export function useAdminTransactionsQuery(params: MaybeRefOrGetter<AdminTransactionListParams> = {}) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.transactions(toValue(params))),
    queryFn: () =>
      api<AdminTransactionListResponse>('/admin/billing/transactions', {
        params: { ...toValue(params) }
      }),
    staleTime: 30_000,
    placeholderData: keepPreviousData
  })
}

export function useAdminAdjustCreditsMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: CreditAdjustment) =>
      api<MessageResponse>('/admin/billing/adjust-credits', {
        method: 'POST',
        body: data
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin'] })
    }
  })
}

// ── Tools ────────────────────────────────────────────────────

interface ToolListResponse {
  status: string
  data: AdminToolOut[]
  meta: PaginationMeta
}

export function useAdminToolsQuery(params: MaybeRefOrGetter<AdminToolListParams> = {}) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.tools(toValue(params))),
    queryFn: () =>
      api<ToolListResponse>('/admin/tools', {
        params: { ...toValue(params) }
      }),
    staleTime: 30_000,
    placeholderData: keepPreviousData
  })
}

export function useAdminToolDetailQuery(toolId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.toolDetail(toValue(toolId))),
    queryFn: () =>
      api<ApiResponse<AdminToolOut>>(`/admin/tools/${toValue(toolId)}`),
    staleTime: 30_000,
    enabled: computed(() => !!toValue(toolId))
  })
}

export function useAdminUpdateToolMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ toolId, data }: { toolId: string, data: AdminToolUpdate }) =>
      api<MessageResponse>(`/admin/tools/${toolId}`, {
        method: 'PATCH',
        body: data
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'tools'] })
      queryClient.invalidateQueries({ queryKey: ['tools'] })
    }
  })
}

export function useAdminToggleToolMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (toolId: string) =>
      api<MessageResponse>(`/admin/tools/${toolId}/toggle`, {
        method: 'POST'
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'tools'] })
      queryClient.invalidateQueries({ queryKey: ['tools'] })
    }
  })
}

// ── AI Models ─────────────────────────────────────────────────

interface AIModelListResponse {
  status: string
  data: AdminAIModelOut[]
  meta: PaginationMeta
}

export function useAdminAIModelsQuery(params: MaybeRefOrGetter<AdminAIModelListParams> = {}) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.aiModels(toValue(params))),
    queryFn: () =>
      api<AIModelListResponse>('/admin/ai-models', {
        params: { ...toValue(params) }
      }),
    staleTime: 30_000,
    placeholderData: keepPreviousData
  })
}

export function useAdminAIModelDetailQuery(modelId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.aiModelDetail(toValue(modelId))),
    queryFn: () =>
      api<ApiResponse<AdminAIModelOut>>(`/admin/ai-models/${toValue(modelId)}`),
    staleTime: 30_000,
    enabled: computed(() => !!toValue(modelId))
  })
}

export function useAdminCreateAIModelMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: AdminAIModelCreate) =>
      api<ApiResponse<AdminAIModelOut>>('/admin/ai-models', {
        method: 'POST',
        body: data
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'ai-models'] })
    }
  })
}

export function useAdminUpdateAIModelMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ modelId, data }: { modelId: string, data: AdminAIModelUpdate }) =>
      api<ApiResponse<AdminAIModelOut>>(`/admin/ai-models/${modelId}`, {
        method: 'PATCH',
        body: data
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'ai-models'] })
    }
  })
}

export function useAdminToggleAIModelMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (modelId: string) =>
      api<MessageResponse>(`/admin/ai-models/${modelId}/toggle`, {
        method: 'POST'
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'ai-models'] })
      queryClient.invalidateQueries({ queryKey: ['ai-models'] })
    }
  })
}

// ── Model lifecycle (health check / catalog poll) ─────────────

export interface ModelLifecycleEvent {
  id: string
  event_type: string
  provider: string | null
  model_id: string | null
  severity: string
  details: Record<string, unknown> | null
  created_at: string | null
}

export function useAdminTriggerHealthCheckMutation() {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () =>
      api<ApiResponse<{ deprecated: number }>>(
        '/admin/ai-models/lifecycle/health-check',
        { method: 'POST' }
      ),
    onSuccess: (res) => {
      // Event log always refreshes (the run itself adds rows). Catalog
      // queries only need invalidation when something actually changed.
      qc.invalidateQueries({ queryKey: ['admin', 'ai-models', 'lifecycle-events'] })
      if ((res.data?.deprecated ?? 0) > 0) {
        qc.invalidateQueries({ queryKey: ['admin', 'ai-models'] })
        qc.invalidateQueries({ queryKey: ['ai-models'] })
      }
    }
  })
}

export function useAdminTriggerCatalogPollMutation() {
  const { api } = useApi()
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () =>
      api<ApiResponse<{ new_models: number }>>(
        '/admin/ai-models/lifecycle/catalog-poll',
        { method: 'POST' }
      ),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ['admin', 'ai-models', 'lifecycle-events'] })
      if ((res.data?.new_models ?? 0) > 0) {
        qc.invalidateQueries({ queryKey: ['admin', 'ai-models'] })
      }
    }
  })
}

export function useAdminLifecycleEventsQuery(limit = 50) {
  const { api } = useApi()
  return useQuery({
    queryKey: ['admin', 'ai-models', 'lifecycle-events', limit],
    queryFn: () =>
      api<ApiResponse<ModelLifecycleEvent[]>>('/admin/ai-models/lifecycle/events', {
        params: { limit }
      }),
    staleTime: 30_000
  })
}

// ── Workflows ─────────────────────────────────────────────────

interface WorkflowListResponse {
  status: string
  data: AdminWorkflowOut[]
  meta: PaginationMeta
}

export function useAdminWorkflowsQuery(params: MaybeRefOrGetter<AdminWorkflowListParams> = {}) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.workflows(toValue(params))),
    queryFn: () =>
      api<WorkflowListResponse>('/admin/workflows', {
        params: { ...toValue(params) }
      }),
    staleTime: 30_000,
    placeholderData: keepPreviousData
  })
}

export function useAdminWorkflowDetailQuery(workflowId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.workflowDetail(toValue(workflowId))),
    queryFn: () =>
      api<ApiResponse<AdminWorkflowDetail>>(`/admin/workflows/${toValue(workflowId)}`),
    staleTime: 30_000,
    enabled: computed(() => !!toValue(workflowId))
  })
}

export function useAdminModerateWorkflowMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ workflowId, data }: { workflowId: string, data: AdminWorkflowUpdate }) =>
      api<MessageResponse>(`/admin/workflows/${workflowId}`, {
        method: 'PATCH',
        body: data
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'workflows'] })
    }
  })
}

// ── Workflow Runs ─────────────────────────────────────────────

interface WorkflowRunListResponse {
  status: string
  data: AdminWorkflowRunOut[]
  meta: { total: number, page: number, limit: number, total_pages: number }
}

export function useAdminWorkflowRunsQuery(params: MaybeRefOrGetter<AdminWorkflowRunListParams> = {}) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => ['admin', 'workflow-runs', toValue(params)]),
    queryFn: () =>
      api<WorkflowRunListResponse>('/admin/workflow-runs', {
        params: { ...toValue(params) }
      }),
    staleTime: 30_000,
    placeholderData: keepPreviousData
  })
}

export function useAdminWorkflowRunDetailQuery(runId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => ['admin', 'workflow-run-detail', toValue(runId)]),
    queryFn: () =>
      api<ApiResponse<AdminWorkflowRunDetail>>(`/admin/workflow-runs/${toValue(runId)}`),
    staleTime: 30_000,
    enabled: computed(() => !!toValue(runId))
  })
}

// ── Knowledge Bases ───────────────────────────────────────────

interface KBListResponse {
  status: string
  data: AdminKBOut[]
  meta: PaginationMeta
}

export function useAdminKnowledgeBasesQuery(params: MaybeRefOrGetter<AdminKBListParams> = {}) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.knowledgeBases(toValue(params))),
    queryFn: () =>
      api<KBListResponse>('/admin/knowledge-bases', {
        params: { ...toValue(params) }
      }),
    staleTime: 30_000,
    placeholderData: keepPreviousData
  })
}

export function useAdminKBDetailQuery(kbId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.kbDetail(toValue(kbId))),
    queryFn: () =>
      api<ApiResponse<AdminKBDetail>>(`/admin/knowledge-bases/${toValue(kbId)}`),
    staleTime: 30_000,
    enabled: computed(() => !!toValue(kbId))
  })
}

export function useAdminModerateKBMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ kbId, data }: { kbId: string, data: AdminKBUpdate }) =>
      api<MessageResponse>(`/admin/knowledge-bases/${kbId}`, {
        method: 'PATCH',
        body: data
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'knowledge-bases'] })
    }
  })
}

// ── Marketplace (Reviews) ─────────────────────────────────────

interface ReviewListResponse {
  status: string
  data: AdminReviewOut[]
  meta: PaginationMeta
}

export function useAdminReviewsQuery(params: MaybeRefOrGetter<AdminReviewListParams> = {}) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.reviews(toValue(params))),
    queryFn: () =>
      api<ReviewListResponse>('/admin/marketplace', {
        params: { ...toValue(params) }
      }),
    staleTime: 30_000,
    placeholderData: keepPreviousData
  })
}

export function useAdminReviewDetailQuery(reviewId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.reviewDetail(toValue(reviewId))),
    queryFn: () =>
      api<ApiResponse<AdminReviewDetail>>(`/admin/marketplace/${toValue(reviewId)}`),
    staleTime: 30_000,
    enabled: computed(() => !!toValue(reviewId))
  })
}

export function useAdminDeleteReviewMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (reviewId: string) =>
      api<MessageResponse>(`/admin/marketplace/${reviewId}`, {
        method: 'DELETE'
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'reviews'] })
    }
  })
}

// ── Custom Tools ──────────────────────────────────────────────

interface CustomToolListResponse {
  status: string
  data: AdminCustomToolOut[]
  meta: PaginationMeta
}

export function useAdminCustomToolsQuery(params: MaybeRefOrGetter<AdminCustomToolListParams> = {}) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.customTools(toValue(params))),
    queryFn: () =>
      api<CustomToolListResponse>('/admin/custom-tools', {
        params: { ...toValue(params) }
      }),
    staleTime: 30_000,
    placeholderData: keepPreviousData
  })
}

export function useAdminCustomToolDetailQuery(toolId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.customToolDetail(toValue(toolId))),
    queryFn: () =>
      api<ApiResponse<AdminCustomToolDetail>>(`/admin/custom-tools/${toValue(toolId)}`),
    staleTime: 30_000,
    enabled: computed(() => !!toValue(toolId))
  })
}

export function useAdminModerateCustomToolMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ toolId, data }: { toolId: string, data: AdminCustomToolUpdate }) =>
      api<MessageResponse>(`/admin/custom-tools/${toolId}`, {
        method: 'PATCH',
        body: data
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'custom-tools'] })
    }
  })
}

// ── MCP Servers ───────────────────────────────────────────────

interface McpServerListResponse {
  status: string
  data: AdminMcpServerOut[]
  meta: PaginationMeta
}

export function useAdminMcpServersQuery(params: MaybeRefOrGetter<AdminMcpServerListParams> = {}) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.mcpServers(toValue(params))),
    queryFn: () =>
      api<McpServerListResponse>('/admin/mcp-servers', {
        params: { ...toValue(params) }
      }),
    staleTime: 30_000,
    placeholderData: keepPreviousData
  })
}

export function useAdminMcpServerDetailQuery(serverId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.mcpServerDetail(toValue(serverId))),
    queryFn: () =>
      api<ApiResponse<AdminMcpServerDetail>>(`/admin/mcp-servers/${toValue(serverId)}`),
    staleTime: 30_000,
    enabled: computed(() => !!toValue(serverId))
  })
}

// ── Schedules ─────────────────────────────────────────────────

interface ScheduleListResponse {
  status: string
  data: AdminScheduleOut[]
  meta: PaginationMeta
}

export function useAdminSchedulesQuery(params: MaybeRefOrGetter<AdminScheduleListParams> = {}) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.schedules(toValue(params))),
    queryFn: () =>
      api<ScheduleListResponse>('/admin/schedules', {
        params: { ...toValue(params) }
      }),
    staleTime: 30_000,
    placeholderData: keepPreviousData
  })
}

export function useAdminScheduleDetailQuery(scheduleId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.scheduleDetail(toValue(scheduleId))),
    queryFn: () =>
      api<ApiResponse<AdminScheduleDetail>>(`/admin/schedules/${toValue(scheduleId)}`),
    staleTime: 30_000,
    enabled: computed(() => !!toValue(scheduleId))
  })
}

// ── Webhooks ──────────────────────────────────────────────────

interface WebhookListResponse {
  status: string
  data: AdminWebhookOut[]
  meta: PaginationMeta
}

export function useAdminWebhooksQuery(params: MaybeRefOrGetter<AdminWebhookListParams> = {}) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.webhooks(toValue(params))),
    queryFn: () =>
      api<WebhookListResponse>('/admin/webhooks', {
        params: { ...toValue(params) }
      }),
    staleTime: 30_000,
    placeholderData: keepPreviousData
  })
}

export function useAdminWebhookDetailQuery(webhookId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.webhookDetail(toValue(webhookId))),
    queryFn: () =>
      api<ApiResponse<AdminWebhookDetail>>(`/admin/webhooks/${toValue(webhookId)}`),
    staleTime: 30_000,
    enabled: computed(() => !!toValue(webhookId))
  })
}

// ── A/B Tests ─────────────────────────────────────────────────

interface ABTestListResponse {
  status: string
  data: AdminABTestOut[]
  meta: PaginationMeta
}

export function useAdminABTestsQuery(params: MaybeRefOrGetter<AdminABTestListParams> = {}) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.abTests(toValue(params))),
    queryFn: () =>
      api<ABTestListResponse>('/admin/ab-tests', {
        params: { ...toValue(params) }
      }),
    staleTime: 30_000,
    placeholderData: keepPreviousData
  })
}

export function useAdminABTestDetailQuery(testId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.abTestDetail(toValue(testId))),
    queryFn: () =>
      api<ApiResponse<AdminABTestDetail>>(`/admin/ab-tests/${toValue(testId)}`),
    staleTime: 30_000,
    enabled: computed(() => !!toValue(testId))
  })
}

// ── Fine-Tuning ───────────────────────────────────────────────

interface FineTuneJobListResponse {
  status: string
  data: AdminFineTuneJobOut[]
  meta: PaginationMeta
}

export function useAdminFineTuneJobsQuery(params: MaybeRefOrGetter<AdminFineTuneJobListParams> = {}) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.fineTuneJobs(toValue(params))),
    queryFn: () =>
      api<FineTuneJobListResponse>('/admin/fine-tuning', {
        params: { ...toValue(params) }
      }),
    staleTime: 30_000,
    placeholderData: keepPreviousData
  })
}

export function useAdminFineTuneJobDetailQuery(jobId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.fineTuneJobDetail(toValue(jobId))),
    queryFn: () =>
      api<ApiResponse<AdminFineTuneJobDetail>>(`/admin/fine-tuning/${toValue(jobId)}`),
    staleTime: 30_000,
    enabled: computed(() => !!toValue(jobId))
  })
}

// ── Alert Rules ───────────────────────────────────────────────

interface AlertRuleListResponse {
  status: string
  data: AdminAlertRuleOut[]
  meta: PaginationMeta
}

export function useAdminAlertRulesQuery(params: MaybeRefOrGetter<AdminAlertRuleListParams> = {}) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.alertRules(toValue(params))),
    queryFn: () =>
      api<AlertRuleListResponse>('/admin/alert-rules', {
        params: { ...toValue(params) }
      }),
    staleTime: 30_000,
    placeholderData: keepPreviousData
  })
}

export function useAdminAlertRuleDetailQuery(ruleId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.alertRuleDetail(toValue(ruleId))),
    queryFn: () =>
      api<ApiResponse<AdminAlertRuleDetail>>(`/admin/alert-rules/${toValue(ruleId)}`),
    staleTime: 30_000,
    enabled: computed(() => !!toValue(ruleId))
  })
}

// ── Platform API Keys ─────────────────────────────────────────

interface PlatformKeyListResponse {
  status: string
  data: AdminPlatformKeyOut[]
  meta: PaginationMeta
}

export function useAdminPlatformKeysQuery(params: MaybeRefOrGetter<AdminPlatformKeyListParams> = {}) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.platformKeys(toValue(params))),
    queryFn: () =>
      api<PlatformKeyListResponse>('/admin/platform-keys', {
        params: { ...toValue(params) }
      }),
    staleTime: 30_000,
    placeholderData: keepPreviousData
  })
}

export function useAdminPlatformKeyDetailQuery(keyId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.platformKeyDetail(toValue(keyId))),
    queryFn: () =>
      api<ApiResponse<AdminPlatformKeyDetail>>(`/admin/platform-keys/${toValue(keyId)}`),
    staleTime: 30_000,
    enabled: computed(() => !!toValue(keyId))
  })
}

export function useAdminRevokePlatformKeyMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (keyId: string) =>
      api<MessageResponse>(`/admin/platform-keys/${keyId}/revoke`, {
        method: 'POST'
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'platform-keys'] })
    }
  })
}

// ── Chat Sessions ────────────────────────────────────────────

interface ChatSessionListResponse {
  status: string
  data: AdminChatSessionOut[]
  meta: PaginationMeta
}

export function useAdminChatSessionsQuery(params: MaybeRefOrGetter<AdminChatSessionListParams> = {}) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.chatSessions(toValue(params))),
    queryFn: () =>
      api<ChatSessionListResponse>('/admin/chat/sessions', {
        params: { ...toValue(params) }
      }),
    staleTime: 30_000,
    placeholderData: keepPreviousData
  })
}

export function useAdminChatSessionDetailQuery(sessionId: MaybeRefOrGetter<string | null>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.admin.chatSessionDetail(toValue(sessionId) ?? '')),
    queryFn: () =>
      api<ApiResponse<AdminChatSessionDetail>>(`/admin/chat/sessions/${toValue(sessionId)}`),
    staleTime: 30_000,
    enabled: computed(() => !!toValue(sessionId))
  })
}
