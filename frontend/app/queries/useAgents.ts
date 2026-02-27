import type { AgentOut, AgentCreate } from '~/types/agent'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useAgentsQuery() {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: queryKeys.agents.all,
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const params = new URLSearchParams({ limit: '20' })
      if (pageParam) params.set('cursor', pageParam)
      return api<ApiResponse<AgentOut[]>>(`/agents?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (lastPage) => lastPage.meta?.next_cursor ?? undefined
  })
}

export function useAgentQuery(id: MaybeRef<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.agents.detail(toValue(id))),
    queryFn: () => api<ApiResponse<AgentOut>>(`/agents/${toValue(id)}`)
  })
}

export function useCreateAgentMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: AgentCreate) =>
      api<ApiResponse<AgentOut>>('/agents', { method: 'POST', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.all })
    }
  })
}

export function useUpdateAgentMutation(id: MaybeRef<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: Partial<AgentCreate>) =>
      api<ApiResponse<AgentOut>>(`/agents/${toValue(id)}`, { method: 'PUT', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.detail(toValue(id)) })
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
