import type { ApiResponse, MessageResponse } from '~/types/api'
import type {
  AdminOverview,
  AdminGrowthData,
  AdminUserOut,
  AdminUserDetail,
  AdminUserUpdate,
  AdminAgentOut,
  AdminRunOut,
  AdminOrgOut,
  CreditAdjustment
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

interface UserListParams {
  search?: string
  tier?: string
  is_active?: boolean
}

interface UserListResponse {
  status: string
  data: AdminUserOut[]
  meta: { next_cursor: string | null, total: number }
}

export function useAdminUsersQuery(params: MaybeRefOrGetter<UserListParams> = {}) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.admin.users(toValue(params))),
    queryFn: ({ pageParam }) =>
      api<UserListResponse>('/admin/users', {
        params: {
          ...toValue(params),
          ...(pageParam ? { cursor: pageParam } : {}),
          limit: 20
        }
      }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    staleTime: 30_000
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

interface AgentListParams {
  search?: string
  is_active?: boolean
  is_public?: boolean
  user_id?: string
}

interface AgentListResponse {
  status: string
  data: AdminAgentOut[]
  meta: { next_cursor: string | null, total: number }
}

export function useAdminAgentsQuery(params: MaybeRefOrGetter<AgentListParams> = {}) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.admin.agents(toValue(params))),
    queryFn: ({ pageParam }) =>
      api<AgentListResponse>('/admin/agents', {
        params: {
          ...toValue(params),
          ...(pageParam ? { cursor: pageParam } : {}),
          limit: 20
        }
      }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    staleTime: 30_000
  })
}

export function useAdminModerateAgentMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ agentId, is_active, is_public }: { agentId: string, is_active?: boolean, is_public?: boolean }) =>
      api<MessageResponse>(`/admin/agents/${agentId}`, {
        method: 'PATCH',
        params: { is_active, is_public }
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'agents'] })
    }
  })
}

// ── Runs ─────────────────────────────────────────────────────

interface RunListParams {
  status?: string
  model?: string
  user_id?: string
}

interface RunListResponse {
  status: string
  data: AdminRunOut[]
  meta: { next_cursor: string | null, total: number }
}

export function useAdminRunsQuery(params: MaybeRefOrGetter<RunListParams> = {}) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.admin.runs(toValue(params))),
    queryFn: ({ pageParam }) =>
      api<RunListResponse>('/admin/runs', {
        params: {
          ...toValue(params),
          ...(pageParam ? { cursor: pageParam } : {}),
          limit: 20
        }
      }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    staleTime: 30_000
  })
}

// ── Orgs ─────────────────────────────────────────────────────

interface OrgListParams {
  search?: string
  is_active?: boolean
}

interface OrgListResponse {
  status: string
  data: AdminOrgOut[]
  meta: { next_cursor: string | null, total: number }
}

export function useAdminOrgsQuery(params: MaybeRefOrGetter<OrgListParams> = {}) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.admin.orgs(toValue(params))),
    queryFn: ({ pageParam }) =>
      api<OrgListResponse>('/admin/orgs', {
        params: {
          ...toValue(params),
          ...(pageParam ? { cursor: pageParam } : {}),
          limit: 20
        }
      }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    staleTime: 30_000
  })
}

// ── Billing ──────────────────────────────────────────────────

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
