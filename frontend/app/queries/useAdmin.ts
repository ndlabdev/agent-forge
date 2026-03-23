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
  AdminWorkflowListParams,
  AdminWorkflowUpdate,
  AdminKBOut,
  AdminKBListParams,
  AdminKBUpdate,
  AdminReviewOut,
  AdminReviewListParams,
  AdminCustomToolOut,
  AdminCustomToolListParams,
  AdminCustomToolUpdate,
  AdminMcpServerOut,
  AdminMcpServerListParams,
  AdminScheduleOut,
  AdminScheduleListParams,
  AdminWebhookOut,
  AdminWebhookListParams,
  AdminABTestOut,
  AdminABTestListParams,
  AdminFineTuneJobOut,
  AdminFineTuneJobListParams,
  AdminAlertRuleOut,
  AdminAlertRuleListParams,
  AdminPlatformKeyOut,
  AdminPlatformKeyListParams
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
      }),
    staleTime: 60_000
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
      api<FineTuneJobListResponse>('/admin/fine-tune-jobs', {
        params: { ...toValue(params) }
      }),
    staleTime: 30_000,
    placeholderData: keepPreviousData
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
