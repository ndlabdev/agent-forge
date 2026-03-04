import type {
  AgentAnalyticsData,
  AnalyticsOverview,
  AnalyticsPeriod,
  CostTrendData,
  ErrorTrendData,
  ModelComparisonData,
  ScheduledVsManualData
} from '~/types/analytics'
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

export function useErrorTrendQuery(period: MaybeRef<AnalyticsPeriod> = 30) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.analytics.errorTrend(toValue(period))),
    queryFn: () =>
      api<ApiResponse<ErrorTrendData>>(`/analytics/error-trends?period=${toValue(period)}`),
    staleTime: 60_000,
    placeholderData: (prev: ApiResponse<ErrorTrendData> | undefined) => prev
  })
}

export function useCostTrendQuery(period: MaybeRef<AnalyticsPeriod> = 30) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.analytics.costTrend(toValue(period))),
    queryFn: () =>
      api<ApiResponse<CostTrendData>>(`/analytics/cost-trends?period=${toValue(period)}`),
    staleTime: 60_000,
    placeholderData: (prev: ApiResponse<CostTrendData> | undefined) => prev
  })
}

export function useModelComparisonQuery(period: MaybeRef<AnalyticsPeriod> = 30) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.analytics.modelComparison(toValue(period))),
    queryFn: () =>
      api<ApiResponse<ModelComparisonData>>(`/analytics/model-comparison?period=${toValue(period)}`),
    staleTime: 60_000,
    placeholderData: (prev: ApiResponse<ModelComparisonData> | undefined) => prev
  })
}

export function useAgentAnalyticsQuery(agentId: MaybeRef<string>, period: MaybeRef<AnalyticsPeriod> = 30) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.analytics.agent(toValue(agentId), toValue(period))),
    queryFn: () =>
      api<ApiResponse<AgentAnalyticsData>>(`/analytics/agents/${toValue(agentId)}?period=${toValue(period)}`),
    staleTime: 60_000,
    placeholderData: (prev: ApiResponse<AgentAnalyticsData> | undefined) => prev
  })
}

export function useScheduledVsManualQuery(period: MaybeRef<AnalyticsPeriod> = 30) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.analytics.scheduledVsManual(toValue(period))),
    queryFn: () =>
      api<ApiResponse<ScheduledVsManualData>>(`/analytics/scheduled-vs-manual?period=${toValue(period)}`),
    staleTime: 60_000,
    placeholderData: (prev: ApiResponse<ScheduledVsManualData> | undefined) => prev
  })
}
