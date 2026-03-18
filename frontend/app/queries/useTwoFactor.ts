import type { ApiResponse, AuthTokens, MessageResponse, TwoFactorSetupData, TwoFactorBackupCodesData } from '~/types/api'
import { queryKeys } from '~/queries/keys'

export function useSetup2FAMutation() {
  const { api } = useApi()

  return useMutation({
    mutationFn: (password: string) =>
      api<ApiResponse<TwoFactorSetupData>>('/auth/2fa/setup', {
        method: 'POST',
        body: { password }
      })
  })
}

export function useConfirm2FAMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (code: string) =>
      api<ApiResponse<TwoFactorBackupCodesData>>('/auth/2fa/confirm', {
        method: 'POST',
        body: { code }
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.user.me })
    }
  })
}

export function useDisable2FAMutation() {
  const { api } = useApi()
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: (password: string) =>
      api<MessageResponse>('/auth/2fa/disable', {
        method: 'POST',
        body: { password }
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.user.me })
    }
  })
}

export function useRegenerateBackupCodesMutation() {
  const { api } = useApi()

  return useMutation({
    mutationFn: (password: string) =>
      api<ApiResponse<TwoFactorBackupCodesData>>('/auth/2fa/backup-codes', {
        method: 'POST',
        body: { password }
      })
  })
}

export function useVerify2FAMutation() {
  const { api } = useApi()
  const accessToken = useState<string | null>('access-token', () => null)

  return useMutation({
    mutationFn: (data: { session_token: string, code: string }) =>
      api<ApiResponse<AuthTokens>>('/auth/2fa/verify', {
        method: 'POST',
        body: data
      }),
    onSuccess: (res) => {
      accessToken.value = res.data.access_token
    }
  })
}

export function useVerify2FABackupMutation() {
  const { api } = useApi()
  const accessToken = useState<string | null>('access-token', () => null)

  return useMutation({
    mutationFn: (data: { session_token: string, backup_code: string }) =>
      api<ApiResponse<AuthTokens>>('/auth/2fa/verify-backup', {
        method: 'POST',
        body: data
      }),
    onSuccess: (res) => {
      accessToken.value = res.data.access_token
    }
  })
}
