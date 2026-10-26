import type { DashboardSummary } from '~/types/dashboard'
import type { ApiResponse } from '~/types/api'

/** The Dashboard in one call. Asked again on every visit — someone back from
 * approving a tool call must not still see it waiting (the last answer shows
 * meanwhile) — and every 30 s while the tab is open, not in the background:
 * what runs now changes; no live connection. */
export function useDashboardSummaryQuery(period: MaybeRefOrGetter<7 | 30>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.dashboard.summary(toValue(period))),
    queryFn: () => api<ApiResponse<DashboardSummary>>(`/dashboard/summary?period=${toValue(period)}`),
    placeholderData: (prev: ApiResponse<DashboardSummary> | undefined) => prev,
    staleTime: 0,
    refetchInterval: 30_000,
    refetchIntervalInBackground: false
  })
}
