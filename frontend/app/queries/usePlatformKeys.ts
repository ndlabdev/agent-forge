import type {
  PlatformKey, PlatformKeyCreated, PlatformKeyCreate,
  PlatformKeyStats, PlatformKeyWebhook, PlatformKeyWebhookCreated, PlatformKeyWebhookCreate
} from '~/types/platform-key'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

// ── Keys ──────────────────────────────────────────────────

export function usePlatformKeysQuery() {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.platformKeys.all,
    queryFn: () => api<ApiResponse<PlatformKey[]>>('/platform-keys'),
    staleTime: 2 * 60_000
  })
}

export function useCreatePlatformKeyMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (data: PlatformKeyCreate) =>
      api<ApiResponse<PlatformKeyCreated>>('/platform-keys', { method: 'POST', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.platformKeys.all })
    }
  })
}

export function useRotatePlatformKeyMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      api<ApiResponse<PlatformKeyCreated>>(`/platform-keys/${id}/rotate`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.platformKeys.all })
    }
  })
}

export function useDeletePlatformKeyMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      api<unknown>(`/platform-keys/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.platformKeys.all })
    }
  })
}

// ── Stats ─────────────────────────────────────────────────

export function usePlatformKeyStatsQuery(keyId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.platformKeys.stats(toValue(keyId))),
    queryFn: () => api<ApiResponse<PlatformKeyStats>>(`/platform-keys/${toValue(keyId)}/stats`),
    staleTime: 60_000,
    enabled: computed(() => !!toValue(keyId))
  })
}

// ── Webhooks ──────────────────────────────────────────────

export function usePlatformKeyWebhooksQuery(keyId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  return useQuery({
    queryKey: computed(() => queryKeys.platformKeys.webhooks(toValue(keyId))),
    queryFn: () => api<ApiResponse<PlatformKeyWebhook[]>>(`/platform-keys/${toValue(keyId)}/webhooks`),
    staleTime: 2 * 60_000,
    enabled: computed(() => !!toValue(keyId))
  })
}

export function useCreatePlatformKeyWebhookMutation(keyId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (data: PlatformKeyWebhookCreate) =>
      api<ApiResponse<PlatformKeyWebhookCreated>>(`/platform-keys/${toValue(keyId)}/webhooks`, { method: 'POST', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.platformKeys.webhooks(toValue(keyId)) })
    }
  })
}

export function useDeletePlatformKeyWebhookMutation(keyId: MaybeRefOrGetter<string>) {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (webhookId: string) =>
      api<unknown>(`/platform-keys/${toValue(keyId)}/webhooks/${webhookId}`, { method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.platformKeys.webhooks(toValue(keyId)) })
    }
  })
}
