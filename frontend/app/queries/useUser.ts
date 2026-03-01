import type { UserOut, UserUpdate, ChangePasswordRequest, MessageResponse } from '~/types/user'
import type { ApiResponse } from '~/types/api'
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

export function useChangePasswordMutation() {
  const { api } = useApi()

  return useMutation({
    mutationFn: (data: ChangePasswordRequest) =>
      api<MessageResponse>('/users/me/change-password', { method: 'POST', body: data })
  })
}
