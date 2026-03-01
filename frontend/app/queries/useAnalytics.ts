import type { AnalyticsOverview, AnalyticsPeriod } from '~/types/analytics'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useAnalyticsOverviewQuery(period: MaybeRef<AnalyticsPeriod> = 30) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.analytics.overview(toValue(period))),
    queryFn: () =>
      api<ApiResponse<AnalyticsOverview>>(`/analytics/overview?period=${toValue(period)}`),
    staleTime: 60_000,
    placeholderData: (prev: ApiResponse<AnalyticsOverview> | undefined) => prev
  })
}
