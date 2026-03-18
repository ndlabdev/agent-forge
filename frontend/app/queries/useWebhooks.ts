import type { WebhookResponse, WebhookUpdate, WebhookTestResult } from '~/types/webhook'
import type { WebhookDelivery } from '~/types/webhook-delivery'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useWebhookQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.webhooks.byAgent(toValue(agentId))),
    queryFn: () =>
      api<WebhookResponse>(`/agents/${toValue(agentId)}/webhooks`),
    staleTime: 60_000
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
  meta: { total: number }
}

export function useWebhookDeliveriesQuery(agentId: MaybeRefOrGetter<string>) {
  const { api } = useApi()

  return useQuery({
    queryKey: computed(() => queryKeys.webhooks.deliveries(toValue(agentId))),
    queryFn: () =>
      api<WebhookDeliveryListResponse>(`/agents/${toValue(agentId)}/webhooks/deliveries`),
    staleTime: 30_000
  })
}
