import { keepPreviousData } from '@tanstack/vue-query'
import type { AgentOut, AgentCreate, AgentExport, AgentFilters, AgentOverview, AgentQuality, AgentUpdate, DeletedAgent, MultiStepAgentCreate, TeamMap } from '~/types/agent'
import type { ApiResponse } from '~/types/api'
import type { AgentRiskProfile } from '~/types/guardrails'
import { queryKeys } from '~/queries/keys'

export function useAgentsQuery(filters: MaybeRef<AgentFilters> = {}) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.agents.filtered(toValue(filters))),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const f = toValue(filters)
      const params = new URLSearchParams({ limit: '20' })
      if (f.search) params.set('search', f.search)
      if (f.model) params.set('model', f.model)
      if (f.tool) params.set('tool', f.tool)
      if (f.space) params.set('space', f.space)
      if (f.sort) params.set('sort', f.sort)
      if (pageParam) params.set('cursor', pageParam)
      return api<ApiResponse<AgentOut[]>>(`/agents?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    placeholderData: keepPreviousData
  })
}

export function useAgentQuery(id: MaybeRefOrGetter<string>, enabled?: MaybeRefOrGetter<boolean>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.agents.detail(toValue(id))),
    queryFn: () => api<ApiResponse<AgentOut>>(`/agents/${toValue(id)}`),
    enabled: enabled != null ? computed(() => toValue(enabled)) : undefined
  })
}

export function useCreateAgentMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: AgentCreate | MultiStepAgentCreate) =>
      api<ApiResponse<AgentOut>>('/agents', { method: 'POST', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.all })
    }
  })
}

export function useUpdateAgentMutation(id: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: Partial<AgentCreate> | AgentUpdate) =>
      api<ApiResponse<AgentOut>>(`/agents/${toValue(id)}`, { method: 'PUT', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.detail(toValue(id)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.agentVersions.byAgent(toValue(id)) })
    }
  })
}

/** Its Prompt Library prompt's text becomes its own instructions (kept in History). */
export function useDetachPromptMutation(id: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => api<ApiResponse<AgentOut>>(`/agents/${toValue(id)}/prompt/detach`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.detail(toValue(id)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.agentVersions.byAgent(toValue(id)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.prompts.all })
    }
  })
}

/** Its own instructions become a Library prompt it then uses. */
export function useSaveToLibraryMutation(id: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: { name: string, description?: string | null }) =>
      api<ApiResponse<AgentOut>>(`/agents/${toValue(id)}/prompt/save-to-library`, { method: 'POST', body }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.detail(toValue(id)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.agentVersions.byAgent(toValue(id)) })
      queryClient.invalidateQueries({ queryKey: queryKeys.prompts.all })
    }
  })
}

export function useImportAgentMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: AgentExport) =>
      api<ApiResponse<AgentOut>>('/agents/import', { method: 'POST', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.all })
    }
  })
}

/** Into the trash (restorable for 30 days) — or, *now*, deleted for good. */
export function useDeleteAgentMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (params: string | { id: string, now?: boolean }) => {
      const { id, now } = typeof params === 'string' ? { id: params, now: false } : params
      return api(`/agents/${id}${now ? '?now=true' : ''}`, { method: 'DELETE' })
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.all })
    }
  })
}

/** The trash: deleted agents you could restore. */
export function useDeletedAgentsQuery(enabled?: MaybeRefOrGetter<boolean>) {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.agents.deleted,
    queryFn: () => api<ApiResponse<DeletedAgent[]>>('/agents/deleted'),
    enabled: enabled != null ? computed(() => toValue(enabled)) : undefined
  })
}

export function useRestoreAgentMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<ApiResponse<AgentOut & {
      restored: { schedules_resumed: number, prompt_missing: boolean }
    }>>(`/agents/${id}/restore`, { method: 'POST' }),
    onSuccess: async (res, id) => {
      // Its page is showing the 410: put the agent back before the refetch so it
      // shows at once.
      const { restored: _, ...agent } = res.data
      await queryClient.resetQueries({ queryKey: queryKeys.agents.detail(id), exact: true })
      queryClient.setQueryData(queryKeys.agents.detail(id), { ...res, data: agent })
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.schedules.all })
    }
  })
}

/** "Delete now" for one in the trash. */
export function usePurgeAgentMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api(`/agents/${id}/purge`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.deleted })
    }
  })
}

export function useDuplicateAgentMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<ApiResponse<AgentOut>>(`/agents/${id}/duplicate`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.all })
    }
  })
}

/** What it has, how it's doing, what deleting it stops — for its managers. */
export function useAgentOverviewQuery(id: MaybeRefOrGetter<string>, enabled?: MaybeRefOrGetter<boolean>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.agents.overview(toValue(id))),
    queryFn: () => api<ApiResponse<AgentOverview>>(`/agents/${toValue(id)}/overview`),
    enabled: enabled != null ? computed(() => !!toValue(id) && toValue(enabled)) : computed(() => !!toValue(id))
  })
}

/** Its tests by version and its real use by month (Overview › Quality). */
export function useAgentQualityQuery(id: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.agents.quality(toValue(id))),
    queryFn: () => api<ApiResponse<AgentQuality>>(`/agents/${toValue(id)}/quality`),
    enabled: computed(() => !!toValue(id))
  })
}

/** Which of the rule of two's three the agent has (docs/GUARDRAILS_PLAN.md G2). */
export function useAgentRiskProfileQuery(id: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.agents.riskProfile(toValue(id))),
    queryFn: () => api<ApiResponse<AgentRiskProfile>>(`/agents/${toValue(id)}/risk-profile`),
    enabled: computed(() => !!toValue(id))
  })
}

/** The Agents page's Team map: who may delegate to whom, and agents with fixed steps (grouped). */
export function useTeamMapQuery(enabled: MaybeRef<boolean> = true) {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.agents.teamMap,
    queryFn: () => api<ApiResponse<TeamMap>>('/agents/team-map'),
    enabled: computed(() => toValue(enabled))
  })
}
