import type { ApiKey, ApiKeyCreate } from '~/types/api-key'
import type { ApiResponse, MessageResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useApiKeysQuery() {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.apiKeys.all,
    queryFn: () => api<ApiResponse<ApiKey[]>>('/api-keys'),
    staleTime: 2 * 60_000
  })
}

export function useCreateApiKeyMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (data: ApiKeyCreate) =>
      api<ApiResponse<ApiKey>>('/api-keys', { method: 'POST', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.apiKeys.all })
    }
  })
}

export function useToggleApiKeyMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      api<ApiResponse<ApiKey>>(`/api-keys/${id}/toggle`, { method: 'PATCH' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.apiKeys.all })
    }
  })
}

export function useDeleteApiKeyMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      api<MessageResponse>(`/api-keys/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.apiKeys.all })
    }
  })
}
