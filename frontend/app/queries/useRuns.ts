import type { RunOut, RunFilters } from '~/types/run'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'
import { keepPreviousData } from '@tanstack/vue-query'

function resolveDatePreset(preset?: string) {
  if (!preset) return { from: undefined, to: undefined }
  const now = new Date()
  switch (preset) {
    case 'today':
      return { from: new Date(now.getFullYear(), now.getMonth(), now.getDate()).toISOString(), to: undefined }
    case '7d':
      return { from: new Date(now.getTime() - 7 * 86400000).toISOString(), to: undefined }
    case '30d':
      return { from: new Date(now.getTime() - 30 * 86400000).toISOString(), to: undefined }
    default:
      return { from: undefined, to: undefined }
  }
}

export function useRunsQuery(filters: MaybeRef<RunFilters> = {}) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.runs.filtered(toValue(filters))),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const f = toValue(filters)
      const { from, to } = resolveDatePreset(f.datePreset)
      const params = new URLSearchParams({ limit: '20' })
      if (f.agent) params.set('agent_id', f.agent)
      if (f.status) params.set('status', f.status)
      if (f.model) params.set('model', f.model)
      if (from) params.set('date_from', from)
      if (to) params.set('date_to', to)
      if (pageParam) params.set('cursor', pageParam)
      return api<ApiResponse<RunOut[]>>(`/runs?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (lastPage) => lastPage.meta?.next_cursor ?? undefined,
    placeholderData: keepPreviousData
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
