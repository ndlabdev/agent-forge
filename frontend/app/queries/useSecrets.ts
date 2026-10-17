import type { Secret, SecretCreate, SecretUpdate } from '~/types/secret'
import type { ApiResponse, MessageResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useSecretsQuery() {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.secrets.all,
    queryFn: () => api<ApiResponse<Secret[]>>('/secrets')
  })
}

export function useCreateSecretMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (data: SecretCreate) =>
      api<ApiResponse<Secret>>('/secrets', { method: 'POST', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.secrets.all })
    }
  })
}

export function useUpdateSecretMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, data }: { id: string, data: SecretUpdate }) =>
      api<ApiResponse<Secret>>(`/secrets/${id}`, { method: 'PATCH', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.secrets.all })
    }
  })
}

export function useToggleSecretMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      api<ApiResponse<Secret>>(`/secrets/${id}/toggle`, { method: 'PATCH' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.secrets.all })
    }
  })
}

export function useDeleteSecretMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      api<MessageResponse>(`/secrets/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.secrets.all })
    }
  })
}

/** An organization's secret you added, taken back as yours (owner / admin). */
export function useMakeSecretPersonalMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      api<ApiResponse<Secret>>(`/secrets/${id}/make-personal`, { method: 'POST' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.secrets.all })
    }
  })
}
