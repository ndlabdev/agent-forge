import type { AlertRuleOut, AlertRuleCreate, AlertRuleUpdate, AlertStats, AlertEventListResponse } from '~/types/alert'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useAlertRulesQuery() {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.alerts.rules,
    queryFn: () => api<ApiResponse<AlertRuleOut[]>>('/alerts/rules'),
    staleTime: 60_000
  })
}

export function useAlertRuleDetailQuery(id: Ref<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.alerts.detail(toValue(id))),
    queryFn: () => api<ApiResponse<AlertRuleOut>>(`/alerts/rules/${toValue(id)}`),
    staleTime: 60_000
  })
}

export function useAlertEventsQuery(enabled?: Ref<boolean>) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: queryKeys.alerts.events,
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const params = new URLSearchParams({ limit: '20' })
      if (pageParam) params.set('cursor', pageParam)
      return api<AlertEventListResponse>(`/alerts/events?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    staleTime: 30_000,
    enabled
  })
}

export function useAlertStatsQuery() {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.alerts.stats,
    queryFn: () => api<ApiResponse<AlertStats>>('/alerts/stats'),
    staleTime: 30_000
  })
}

export function useCreateAlertRuleMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: AlertRuleCreate) =>
      api<ApiResponse<AlertRuleOut>>('/alerts/rules', { method: 'POST', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.alerts.all })
    }
  })
}

export function useUpdateAlertRuleMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (params: { id: string, data: AlertRuleUpdate }) =>
      api<ApiResponse<AlertRuleOut>>(`/alerts/rules/${params.id}`, { method: 'PATCH', body: params.data }),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.alerts.rules })
      queryClient.invalidateQueries({ queryKey: queryKeys.alerts.detail(variables.id) })
      queryClient.invalidateQueries({ queryKey: queryKeys.alerts.stats })
    }
  })
}

export function useDeleteAlertRuleMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (id: string) =>
      api(`/alerts/rules/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.alerts.all })
    }
  })
}
