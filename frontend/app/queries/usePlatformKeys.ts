import type { PlatformKey, PlatformKeyCreated, PlatformKeyCreate } from '~/types/platform-key'
import type { ApiResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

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

export function useDeletePlatformKeyMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      api<void>(`/platform-keys/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.platformKeys.all })
    }
  })
}
