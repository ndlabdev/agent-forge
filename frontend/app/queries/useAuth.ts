import type { ApiResponse, AuthTokens } from '~/types/api'

export function useLoginMutation() {
  const { api } = useApi()
  const accessToken = useState<string | null>('access-token', () => null)

  return useMutation({
    mutationFn: (data: { email: string; password: string }) =>
      api<ApiResponse<AuthTokens>>('/auth/login', {
        method: 'POST',
        body: data
      }),
    onSuccess: (res) => {
      accessToken.value = res.data.access_token
    }
  })
}

export function useRegisterMutation() {
  const { api } = useApi()
  const accessToken = useState<string | null>('access-token', () => null)

  return useMutation({
    mutationFn: (data: { email: string; password: string; name?: string }) =>
      api<ApiResponse<AuthTokens>>('/auth/register', {
        method: 'POST',
        body: data
      }),
    onSuccess: (res) => {
      accessToken.value = res.data.access_token
    }
  })
}

export function useLogoutMutation() {
  const { api } = useApi()
  const accessToken = useState<string | null>('access-token', () => null)
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: () => api('/auth/logout', { method: 'POST' }),
    onSettled: () => {
      accessToken.value = null
      queryClient.clear()
      navigateTo('/login')
    }
  })
}
