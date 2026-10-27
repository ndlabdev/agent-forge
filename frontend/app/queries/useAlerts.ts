import { keepPreviousData } from '@tanstack/vue-query'
import type {
  AlertIncidentListResponse, AlertIncidentOut, AlertPreview, AlertPreviewRequest,
  AlertRuleCreate, AlertRuleOut, AlertRuleUpdate, AlertSummary
} from '~/types/alert'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

// docs/ALERTS_PLAN.md: rules, the incidents they open, the page at a glance.
// The page follows the space selected in the app (switching it refetches all).

export function useAlertRulesQuery(enabled?: MaybeRefOrGetter<boolean>) {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.alerts.rules,
    queryFn: () => api<ApiResponse<AlertRuleOut[]>>('/alerts/rules'),
    enabled: enabled != null ? computed(() => toValue(enabled)) : undefined
  })
}

/** One agent's rules and its latest alerts (its Alerts tab). */
export function useAgentAlertRulesQuery(agentId: MaybeRefOrGetter<string>, enabled?: MaybeRefOrGetter<boolean>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.alerts.agentRules(toValue(agentId))),
    queryFn: () => api<ApiResponse<AlertRuleOut[]>>(`/alerts/rules?agent_id=${encodeURIComponent(toValue(agentId))}`),
    enabled: enabled != null ? computed(() => toValue(enabled)) : undefined
  })
}

export function useAlertRuleDetailQuery(id: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.alerts.detail(toValue(id))),
    queryFn: () => api<ApiResponse<AlertRuleOut>>(`/alerts/rules/${toValue(id)}`)
  })
}

export function useAlertSummaryQuery() {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.alerts.summary,
    queryFn: () => api<ApiResponse<AlertSummary>>('/alerts/summary'),
    staleTime: 30_000
  })
}

/** Incidents, open first: all of them, the open or the ended ones, of one rule or one agent. */
export function useAlertIncidentsQuery(
  filters: MaybeRefOrGetter<{ state?: 'open' | 'ended' | 'all', rule_id?: string, agent_id?: string, limit?: number, since_incidents?: boolean }>,
  enabled?: MaybeRefOrGetter<boolean>
) {
  const { api } = useApi()
  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.alerts.incidents(toValue(filters))),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const f = toValue(filters)
      const params = new URLSearchParams({ state: f.state ?? 'all', limit: String(f.limit ?? 20) })
      if (f.rule_id) params.set('rule_id', f.rule_id)
      if (f.agent_id) params.set('agent_id', f.agent_id)
      if (f.since_incidents) params.set('since_incidents', 'true')
      if (pageParam) params.set('cursor', pageParam)
      return api<AlertIncidentListResponse>(`/alerts/incidents?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    staleTime: 30_000,
    enabled: enabled != null ? computed(() => toValue(enabled)) : undefined
  })
}

export function useAlertIncidentQuery(id: MaybeRefOrGetter<string | undefined>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.alerts.incident(toValue(id) ?? '')),
    queryFn: () => api<ApiResponse<AlertIncidentOut>>(`/alerts/incidents/${toValue(id)}`),
    enabled: computed(() => !!toValue(id))
  })
}

/** The unsaved rule replayed on the last 30 days. */
export function useAlertPreviewQuery(spec: MaybeRefOrGetter<AlertPreviewRequest | null>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.alerts.preview(toValue(spec) ?? {})),
    queryFn: () => api<ApiResponse<AlertPreview>>('/alerts/rules/preview', { method: 'POST', body: toValue(spec)! }),
    enabled: computed(() => !!toValue(spec)),
    staleTime: 60_000,
    placeholderData: keepPreviousData
  })
}

function useRefreshAlerts() {
  const queryClient = useQueryClient()
  return () => queryClient.invalidateQueries({ queryKey: queryKeys.alerts.all })
}

export function useCreateAlertRuleMutation() {
  const { api } = useApi()
  const refresh = useRefreshAlerts()
  return useMutation({
    mutationFn: (data: AlertRuleCreate) => api<ApiResponse<AlertRuleOut>>('/alerts/rules', { method: 'POST', body: data }),
    onSuccess: refresh
  })
}

export function useUpdateAlertRuleMutation() {
  const { api } = useApi()
  const refresh = useRefreshAlerts()
  return useMutation({
    mutationFn: (params: { id: string, data: AlertRuleUpdate }) =>
      api<ApiResponse<AlertRuleOut>>(`/alerts/rules/${params.id}`, { method: 'PATCH', body: params.data }),
    onSuccess: refresh
  })
}

/** Snooze a rule for some minutes; 0 wakes it. */
export function useSnoozeAlertRuleMutation() {
  const { api } = useApi()
  const refresh = useRefreshAlerts()
  return useMutation({
    mutationFn: (params: { id: string, minutes: number }) =>
      api<ApiResponse<AlertRuleOut>>(`/alerts/rules/${params.id}/snooze`, { method: 'POST', body: { minutes: params.minutes } }),
    onSuccess: refresh
  })
}

/** No more reminders of this incident (its end is still told). */
export function useMuteAlertIncidentMutation() {
  const { api } = useApi()
  const refresh = useRefreshAlerts()
  return useMutation({
    mutationFn: (params: { id: string, muted: boolean }) =>
      api<ApiResponse<AlertIncidentOut>>(`/alerts/incidents/${params.id}/mute`, { method: 'POST', body: { muted: params.muted } }),
    onSuccess: refresh
  })
}

export function useDeleteAlertRuleMutation() {
  const { api } = useApi()
  const refresh = useRefreshAlerts()
  return useMutation({
    mutationFn: (id: string) => api(`/alerts/rules/${id}`, { method: 'DELETE' }),
    onSuccess: refresh
  })
}
