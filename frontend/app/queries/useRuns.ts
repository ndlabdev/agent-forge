import type { RunOut } from '~/types/run'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useRunsQuery(agentId?: MaybeRef<string | undefined>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => {
      const id = toValue(agentId)
      return id ? queryKeys.runs.byAgent(id) : queryKeys.runs.all
    }),
    queryFn: () => {
      const id = toValue(agentId)
      const params = new URLSearchParams({ limit: '50' })
      if (id) params.set('agent_id', id)
      return api<ApiResponse<RunOut[]>>(`/api/v1/runs?${params}`)
    }
  })
}

export function useRunQuery(id: MaybeRef<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.runs.detail(toValue(id))),
    queryFn: () => api<ApiResponse<RunOut>>(`/api/v1/runs/${toValue(id)}`),
    refetchInterval: (query) => {
      const status = query.state.data?.data?.status
      return status === 'pending' || status === 'running' ? 2000 : false
    }
  })
}

export function useStartRunMutation(agentId: MaybeRef<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (task: string) =>
      api<ApiResponse<RunOut>>(`/api/v1/agents/${toValue(agentId)}/run`, {
        method: 'POST',
        body: { task }
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.runs.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.credits.balance })
    }
  })
}
