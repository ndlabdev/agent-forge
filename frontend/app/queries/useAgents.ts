import { keepPreviousData } from '@tanstack/vue-query'
import type { AgentOut, AgentCreate, AgentExport, AgentFilters, AgentUpdate, MultiStepAgentCreate } from '~/types/agent'
import type { ApiResponse } from '~/types/api'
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

export function useDeleteAgentMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (id: string) =>
      api(`/agents/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.all })
    }
  })
}
