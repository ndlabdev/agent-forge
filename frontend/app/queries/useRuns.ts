import type { RunOut } from '~/types/run'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

interface RunsQueryOptions {
  agentId?: MaybeRef<string | undefined>
  status?: MaybeRef<string | undefined>
}

export function useRunsQuery(options: RunsQueryOptions = {}) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => {
      const agentId = toValue(options.agentId)
      const status = toValue(options.status)
      return queryKeys.runs.filtered(status, agentId)
    }),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const agentId = toValue(options.agentId)
      const status = toValue(options.status)
      const params = new URLSearchParams({ limit: '20' })
      if (agentId) params.set('agent_id', agentId)
      if (status) params.set('status', status)
      if (pageParam) params.set('cursor', pageParam)
      return api<ApiResponse<RunOut[]>>(`/runs?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (lastPage) => lastPage.meta?.next_cursor ?? undefined,
  })
}

export function useRunQuery(id: MaybeRef<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.runs.detail(toValue(id))),
    queryFn: () => api<ApiResponse<RunOut>>(`/runs/${toValue(id)}`),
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
      api<ApiResponse<RunOut>>(`/agents/${toValue(agentId)}/run`, {
        method: 'POST',
        body: { task }
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.runs.all })
      queryClient.invalidateQueries({ queryKey: queryKeys.credits.balance })
    }
  })
}
