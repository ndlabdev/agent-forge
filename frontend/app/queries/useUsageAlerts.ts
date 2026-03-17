import type { UsageAlertOut, UsageAlertUpdate } from '~/types/usage-alert'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useUsageAlertQuery() {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.usageAlerts.settings,
    queryFn: () => api<ApiResponse<UsageAlertOut>>('/usage-alerts'),
    staleTime: 60_000
  })
}

export function useUpdateUsageAlertMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: UsageAlertUpdate) =>
      api<ApiResponse<UsageAlertOut>>('/usage-alerts', { method: 'PUT', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.usageAlerts.settings })
    }
  })
}
