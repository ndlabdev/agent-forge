import type { AgentOut, AgentCreate } from '~/types/agent'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useAgentsQuery() {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.agents.all,
    queryFn: () => api<ApiResponse<AgentOut[]>>('/api/v1/agents?limit=50')
  })
}

export function useAgentQuery(id: MaybeRef<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.agents.detail(toValue(id))),
    queryFn: () => api<ApiResponse<AgentOut>>(`/api/v1/agents/${toValue(id)}`)
  })
}

export function useCreateAgentMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: AgentCreate) =>
      api<ApiResponse<AgentOut>>('/api/v1/agents', { method: 'POST', body: data }),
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
      api<ApiResponse<AgentOut>>(`/api/v1/agents/${toValue(id)}`, { method: 'PUT', body: data }),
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
      api(`/api/v1/agents/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.agents.all })
    }
  })
}
