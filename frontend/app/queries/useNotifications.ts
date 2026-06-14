import type {
  NotificationListResponse,
  NotificationSettingResponse,
  NotificationSettingUpdate,
  UnreadCountResponse
} from '~/types/notification'
import { queryKeys } from '~/queries/keys'

export function useNotificationsQuery(unreadOnly: MaybeRefOrGetter<boolean> = false) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.notifications.list(toValue(unreadOnly))),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const params = new URLSearchParams({ limit: '20' })
      if (toValue(unreadOnly)) params.set('unread_only', 'true')
      if (pageParam) params.set('cursor', pageParam)
      return api<NotificationListResponse>(`/notifications?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    staleTime: 30_000
  })
}

export function useUnreadCountQuery() {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.notifications.unread,
    queryFn: () => api<UnreadCountResponse>('/notifications/unread-count'),
    staleTime: 30_000,
    // Real-time updates arrive via useNotificationStream (WebSocket); this long
    // interval is just a safety net in case the socket drops.
    refetchInterval: 300_000
  })
}

export function useMarkReadMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (notificationId: string) =>
      api(`/notifications/${notificationId}/read`, { method: 'PATCH' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.notifications.all })
    }
  })
}

export function useMarkAllReadMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: () =>
      api('/notifications/read-all', { method: 'PATCH' }),
    onSuccess: () => {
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
