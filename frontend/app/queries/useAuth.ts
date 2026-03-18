import type { ApiResponse, AuthTokens, MessageResponse, TwoFactorChallenge } from '~/types/api'
import { queryKeys } from '~/queries/keys'

type LoginResponse = ApiResponse<AuthTokens | TwoFactorChallenge>

export function useLoginMutation() {
  const { api } = useApi()
  const accessToken = useState<string | null>('access-token', () => null)

  return useMutation({
    mutationFn: (data: { email: string, password: string }) =>
      api<LoginResponse>('/auth/login', {
        method: 'POST',
        body: data
      }),
    onSuccess: (res) => {
      if ('access_token' in res.data) {
        accessToken.value = res.data.access_token
      }
    }
  })
}

export function useRegisterMutation() {
  const { api } = useApi()
  const accessToken = useState<string | null>('access-token', () => null)

  return useMutation({
    mutationFn: (data: { email: string, password: string, name?: string }) =>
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

export function useVerifyEmailMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (token: string) =>
      api<MessageResponse>('/auth/verify-email', { method: 'POST', body: { token } }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.user.me })
    }
  })
}

export function useForgotPasswordMutation() {
  const { api } = useApi()

  return useMutation({
    mutationFn: (data: { email: string }) =>
      api<MessageResponse>('/auth/forgot-password', { method: 'POST', body: data })
  })
}

export function useResendVerificationMutation() {
  const { api } = useApi()

  return useMutation({
    mutationFn: () =>
      api<MessageResponse>('/auth/resend-verification', { method: 'POST' })
  })
}
