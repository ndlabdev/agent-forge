import type { WebhookResponse, WebhookUpdate, WebhookTestResult, MemberWebhook } from '~/types/webhook'
import type { WebhookDelivery } from '~/types/webhook-delivery'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useWebhookQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.webhooks.byAgent(toValue(agentId))),
    queryFn: () =>
      api<WebhookResponse>(`/agents/${toValue(agentId)}/webhooks`)
  })
}

/** Enable the agent's webhook (the first time: makes its trigger URL). */
export function useEnableWebhookMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: () => api<WebhookResponse>(`/agents/${toValue(agentId)}/webhooks/enable`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.webhooks.byAgent(toValue(agentId)) })
    }
  })
}

/** Send a run's callback again (a new delivery). */
export function useResendDeliveryMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (deliveryId: string) =>
      api(`/agents/${toValue(agentId)}/webhooks/deliveries/${deliveryId}/resend`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['webhooks'] })
    }
  })
}

export function useUpdateWebhookMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: WebhookUpdate) =>
      api<WebhookResponse>(`/agents/${toValue(agentId)}/webhooks`, {
        method: 'PUT',
        body: data
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: queryKeys.webhooks.byAgent(toValue(agentId))
      })
    }
  })
}

export function useRegenerateTokenMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: () =>
      api<WebhookResponse>(`/agents/${toValue(agentId)}/webhooks/regenerate`, {
        method: 'POST'
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: queryKeys.webhooks.byAgent(toValue(agentId))
      })
    }
  })
}

export function useTestWebhookMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (callbackUrl?: string) =>
      api<ApiResponse<WebhookTestResult>>(
        `/agents/${toValue(agentId)}/webhooks/test`,
        {
          method: 'POST',
          body: callbackUrl ? { callback_url: callbackUrl } : {}
        }
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: queryKeys.webhooks.deliveries(toValue(agentId))
      })
    }
  })
}

interface WebhookDeliveryListResponse {
  status: string
  data: WebhookDelivery[]
  meta: { next_cursor: string | null, total: number }
}

export function useWebhookDeliveriesQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useInfiniteQuery({
    queryKey: computed(() => queryKeys.webhooks.deliveries(toValue(agentId))),
    queryFn: ({ pageParam }: { pageParam: string | undefined }) => {
      const params = new URLSearchParams({ limit: '20' })
      if (pageParam) params.set('cursor', pageParam)
      return api<WebhookDeliveryListResponse>(`/agents/${toValue(agentId)}/webhooks/deliveries?${params}`)
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.meta?.next_cursor ?? undefined,
    // While a delivery is still on its way, look again now and then.
    refetchInterval: q => q.state.data?.pages.some(p => p.data.some(d => d.state && d.state !== 'done' && d.state !== 'failed'))
      ? 10_000
      : false,
    staleTime: 30_000
  })
}

/** Members' webhooks on an organization's agent — for its owner (can_manage). */
export function useMemberWebhooksQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => [...queryKeys.webhooks.byAgent(toValue(agentId)), 'members']),
    queryFn: () => api<{ data: MemberWebhook[], meta: { can_manage: boolean } }>(`/agents/${toValue(agentId)}/webhooks/members`),
    staleTime: 30_000
  })
}

/** The organization's owner turns a member's webhook off (only its member turns it on). */
export function useDisableMemberWebhookMutation(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (webhookId: string) =>
      api(`/agents/${toValue(agentId)}/webhooks/${webhookId}/disable`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.webhooks.byAgent(toValue(agentId)) })
    }
  })
}
