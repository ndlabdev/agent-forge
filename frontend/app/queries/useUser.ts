import type { UserOut } from '~/types/user'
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

export function useFetchMe() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return () => queryClient.fetchQuery({
    queryKey: queryKeys.user.me,
    queryFn: () => api<ApiResponse<UserOut>>('/users/me'),
    staleTime: 5 * 60_000
  })
}
