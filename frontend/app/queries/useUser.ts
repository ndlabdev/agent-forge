import type { UserOut, UserUpdate, ChangePasswordRequest, DeleteAccountRequest } from '~/types/user'
import type { ApiResponse, MessageResponse } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useUserQuery() {
  const { api } = useApi()

  return useQuery({
    queryKey: queryKeys.user.me,
    queryFn: () => api<ApiResponse<UserOut>>('/users/me'),
    staleTime: 5 * 60_000
  })
}

export function useUpdateProfileMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: UserUpdate) =>
      api<ApiResponse<UserOut>>('/users/me', { method: 'PATCH', body: data }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.user.me })
    }
  })
}

export function useUploadAvatarMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (file: File) => {
      const formData = new FormData()
      formData.append('file', file)
      return api<ApiResponse<UserOut>>('/users/me/avatar', { method: 'POST', body: formData })
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.user.me })
    }
  })
}

export function useRemoveAvatarMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: () =>
      api<ApiResponse<UserOut>>('/users/me/avatar', { method: 'DELETE' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.user.me })
    }
  })
}

export function useChangePasswordMutation() {
  const { api } = useApi()

  return useMutation({
    mutationFn: (data: ChangePasswordRequest) =>
      api<MessageResponse>('/users/me/change-password', { method: 'POST', body: data })
  })
}

export function useRevokeSessionsMutation() {
  const { api } = useApi()
  const accessToken = useState<string | null>('access-token', () => null)
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: () =>
      api<MessageResponse>('/users/me/revoke-sessions', { method: 'POST' }),
    onSuccess: () => {
      accessToken.value = null
      queryClient.clear()
      navigateTo('/login')
    }
  })
}

export function useSendTestEmailMutation() {
  const { api } = useApi()

  return useMutation({
    mutationFn: () =>
      api<MessageResponse>('/users/me/test-email', { method: 'POST' })
  })
}

export function useDeleteAccountMutation() {
  const { api } = useApi()
  const accessToken = useState<string | null>('access-token', () => null)
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (data: DeleteAccountRequest) =>
      api<MessageResponse>('/users/me', { method: 'DELETE', body: data }),
    onSuccess: () => {
      accessToken.value = null
      queryClient.clear()
      navigateTo('/login')
    }
  })
}
