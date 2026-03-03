import type {
  NotificationListResponse,
  NotificationSettingResponse,
  NotificationSettingUpdate,
  UnreadCountResponse
} from '~/types/notification'
import { queryKeys } from '~/queries/keys'

export function useNotificationsQuery(page: MaybeRefOrGetter<number> = 1) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.notifications.list(toValue(page))),
    queryFn: () =>
      api<NotificationListResponse>(`/notifications?page=${toValue(page)}&limit=20`),
    staleTime: 30_000,
  })
}

export function useUnreadCountQuery() {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.notifications.unread,
    queryFn: () => api<UnreadCountResponse>('/notifications/unread-count'),
    staleTime: 30_000,
    refetchInterval: 30_000,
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
    staleTime: 5 * 60_000,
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
