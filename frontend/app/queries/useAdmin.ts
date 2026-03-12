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
  AdminToolListParams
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
