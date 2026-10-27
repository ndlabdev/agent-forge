import type {
  NotificationFilters,
  NotificationKinds,
  NotificationListResponse,
  NotificationSettingResponse,
  NotificationSettingUpdate,
  UnreadCountResponse
} from '~/types/notification'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

// docs/NOTIFICATIONS_PLAN.md: the list (repeats put together, in your time
// zone), counts, the kinds and those turned off. New ones arrive live
// (useNotificationStream), which refetches everything under 'notifications'.

function timeZone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
  } catch {
    return 'UTC'
  }
}

export function useNotificationsQuery(filters: MaybeRefOrGetter<NotificationFilters> = {}, limit = 20,
  enabled?: MaybeRefOrGetter<boolean>) {
  const { api } = useApi()
  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.notifications.list({ ...toValue(filters), limit })),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const f = toValue(filters)
      const params = new URLSearchParams({ limit: String(limit), tz: timeZone() })
      if (f.group) params.set('group', f.group)
      if (f.kind) params.set('kind', f.kind)
      if (f.agent_id) params.set('agent_id', f.agent_id)
      if (f.q?.trim()) params.set('q', f.q.trim())
      if (f.unread_only) params.set('unread_only', 'true')
      if (pageParam) params.set('cursor', pageParam)
      return api<NotificationListResponse>(`/notifications?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    staleTime: 30_000,
    enabled: enabled != null ? computed(() => toValue(enabled)) : undefined
  })
}

export function useUnreadCountQuery() {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.notifications.unread,
    queryFn: () => api<UnreadCountResponse>('/notifications/unread-count'),
    staleTime: 30_000,
    // Every kind arrives live (useNotificationStream); this is the safety net.
    refetchInterval: 300_000
  })
}

export function useNotificationKindsQuery() {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.notifications.kinds,
    queryFn: () => api<ApiResponse<NotificationKinds>>('/notifications/kinds'),
    staleTime: 10 * 60_000
  })
}

function useRefresh() {
  const queryClient = useQueryClient()
  return () => queryClient.invalidateQueries({ queryKey: queryKeys.notifications.all })
}

/** Mark these read (a list item's ids). */
export function useMarkReadMutation() {
  const { api } = useApi()
  const refresh = useRefresh()
  return useMutation({
    mutationFn: (ids: string[]) => api('/notifications/read', { method: 'PATCH', body: { ids } }),
    onSuccess: refresh
  })
}

/** Mark all read — or all of one group. */
export function useMarkAllReadMutation() {
  const { api } = useApi()
  const refresh = useRefresh()
  return useMutation({
    mutationFn: (group?: string) =>
      api(`/notifications/read-all${group ? `?group=${encodeURIComponent(group)}` : ''}`, { method: 'PATCH' }),
    onSuccess: refresh
  })
}

export function useDeleteReadMutation() {
  const { api } = useApi()
  const refresh = useRefresh()
  return useMutation({
    mutationFn: () => api<ApiResponse<{ deleted: number }>>('/notifications/read', { method: 'DELETE' }),
    onSuccess: refresh
  })
}

/** Turn a kind off (or back on) in the app. */
export function useMuteKindMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (p: { kind: string, muted: boolean }) =>
      api<ApiResponse<{ muted: string[] }>>('/notifications/mutes', { method: 'PUT', body: p }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.notifications.kinds })
      queryClient.invalidateQueries({ queryKey: queryKeys.notifications.all })
    }
  })
}

export function useNotificationSettingsQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.notifications.settings(toValue(agentId))),
    queryFn: () =>
      api<NotificationSettingResponse>(`/agents/${toValue(agentId)}/notification-settings`),
    staleTime: 5 * 60_000
  })
}

export function useUpdateNotificationSettingsMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (data: NotificationSettingUpdate) =>
      api<NotificationSettingResponse>(`/agents/${toValue(agentId)}/notification-settings`, {
        method: 'PUT',
        body: data
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: queryKeys.notifications.settings(toValue(agentId))
      })
    }
  })
}
