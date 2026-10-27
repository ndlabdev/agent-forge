import type { AgentAnalyticsData, AnalyticsPeriod, ReportData, ReportFilter } from '~/types/analytics'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

/** The Analytics page's query string (docs/ANALYTICS_PLAN.md §6): a period or
 * a date range, and optionally one agent and one source. */
export function reportParams(f: ReportFilter): URLSearchParams {
  const p = new URLSearchParams()
  if (f.start && f.end) {
    p.set('start', f.start)
    p.set('end', f.end)
  } else {
    p.set('period', String(f.period ?? 30))
  }
  if (f.agent) p.set('agent_id', f.agent)
  if (f.source) p.set('source', f.source)
  return p
}

export type AnalyticsReport = 'summary' | 'cost_by_agent' | 'runs'

export function useExportAnalytics() {
  const config = useRuntimeConfig()
  const { ensureToken } = useApi()

  async function exportAnalytics(report: AnalyticsReport, filter: ReportFilter) {
    const token = await ensureToken()
    // The export takes start_date / end_date for a range.
    const p = reportParams(filter)
    if (p.has('start')) {
      p.set('start_date', p.get('start')!)
      p.set('end_date', p.get('end')!)
      p.delete('start')
      p.delete('end')
    }
    p.set('report', report)
    p.set('format', 'csv')
    const blob = await $fetch<Blob>(`/analytics/export?${p}`, {
      baseURL: config.public.apiBase,
      headers: { Authorization: `Bearer ${token}` },
      responseType: 'blob'
    })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${report.replace(/_/g, '-')}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  return { exportAnalytics }
}

/** The Analytics page in one call. */
export function useAnalyticsReportQuery(filter: MaybeRefOrGetter<ReportFilter>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.analytics.report(reportParams(toValue(filter)).toString())),
    queryFn: () => api<ApiResponse<ReportData>>(`/analytics/report?${reportParams(toValue(filter))}`),
    placeholderData: (prev: ApiResponse<ReportData> | undefined) => prev
  })
}

export function useAgentAnalyticsQuery(agentId: MaybeRef<string>, period: MaybeRef<AnalyticsPeriod> = 30,
  enabled?: MaybeRefOrGetter<boolean>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.analytics.agent(toValue(agentId), String(toValue(period)))),
    queryFn: () =>
      api<ApiResponse<AgentAnalyticsData>>(`/analytics/agents/${toValue(agentId)}?period=${toValue(period)}`),
    placeholderData: (prev: ApiResponse<AgentAnalyticsData> | undefined) => prev,
    enabled: enabled != null ? computed(() => toValue(enabled)) : undefined
  })
}
