import type {
  AgentAnalyticsData,
  AnalyticsFilter,
  AnalyticsOverview,
  AnalyticsPeriod,
  CostTrendData,
  ErrorTrendData,
  ModelComparisonData,
  ScheduledVsManualData
} from '~/types/analytics'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

function buildQueryString(filter: AnalyticsFilter): string {
  if (filter.type === 'custom') {
    return `start_date=${filter.range.start}&end_date=${filter.range.end}`
  }
  return `period=${filter.period}`
}

function filterKey(filter: AnalyticsFilter): string {
  if (filter.type === 'custom') return `${filter.range.start}_${filter.range.end}`
  return String(filter.period)
}

export type AnalyticsReport = 'summary' | 'cost_by_agent' | 'runs'

export function useExportAnalytics() {
  const config = useRuntimeConfig()
  const { ensureToken } = useApi()

  async function exportAnalytics(report: AnalyticsReport, filter: AnalyticsFilter) {
    const token = await ensureToken()
    const blob = await $fetch<Blob>(
      `/analytics/export?report=${report}&format=csv&${buildQueryString(filter)}`,
      {
        baseURL: config.public.apiBase,
        headers: { Authorization: `Bearer ${token}` },
        responseType: 'blob'
      }
    )
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${report.replace(/_/g, '-')}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  return { exportAnalytics }
}

export function useAnalyticsOverviewQuery(filter: MaybeRef<AnalyticsFilter>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.analytics.overview(filterKey(toValue(filter)))),
    queryFn: () =>
      api<ApiResponse<AnalyticsOverview>>(`/analytics/overview?${buildQueryString(toValue(filter))}`),
    placeholderData: (prev: ApiResponse<AnalyticsOverview> | undefined) => prev
  })
}

export function useErrorTrendQuery(filter: MaybeRef<AnalyticsFilter>, enabled?: MaybeRef<boolean>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.analytics.errorTrend(filterKey(toValue(filter)))),
    queryFn: () =>
      api<ApiResponse<ErrorTrendData>>(`/analytics/error-trends?${buildQueryString(toValue(filter))}`),
    placeholderData: (prev: ApiResponse<ErrorTrendData> | undefined) => prev,
    enabled
  })
}

export function useCostTrendQuery(filter: MaybeRef<AnalyticsFilter>, enabled?: MaybeRef<boolean>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.analytics.costTrend(filterKey(toValue(filter)))),
    queryFn: () =>
      api<ApiResponse<CostTrendData>>(`/analytics/cost-trends?${buildQueryString(toValue(filter))}`),
    placeholderData: (prev: ApiResponse<CostTrendData> | undefined) => prev,
    enabled
  })
}

export function useModelComparisonQuery(filter: MaybeRef<AnalyticsFilter>, enabled?: MaybeRef<boolean>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.analytics.modelComparison(filterKey(toValue(filter)))),
    queryFn: () =>
      api<ApiResponse<ModelComparisonData>>(`/analytics/model-comparison?${buildQueryString(toValue(filter))}`),
    placeholderData: (prev: ApiResponse<ModelComparisonData> | undefined) => prev,
    enabled
  })
}

export function useAgentAnalyticsQuery(agentId: MaybeRef<string>, period: MaybeRef<AnalyticsPeriod> = 30) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.analytics.agent(toValue(agentId), String(toValue(period)))),
    queryFn: () =>
      api<ApiResponse<AgentAnalyticsData>>(`/analytics/agents/${toValue(agentId)}?period=${toValue(period)}`),
    placeholderData: (prev: ApiResponse<AgentAnalyticsData> | undefined) => prev
  })
}

export function useScheduledVsManualQuery(filter: MaybeRef<AnalyticsFilter>, enabled?: MaybeRef<boolean>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.analytics.scheduledVsManual(filterKey(toValue(filter)))),
    queryFn: () =>
      api<ApiResponse<ScheduledVsManualData>>(`/analytics/scheduled-vs-manual?${buildQueryString(toValue(filter))}`),
    placeholderData: (prev: ApiResponse<ScheduledVsManualData> | undefined) => prev,
    enabled
  })
}
