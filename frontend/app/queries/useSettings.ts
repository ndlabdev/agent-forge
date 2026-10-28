import type { ApiResponse, MessageResponse } from '~/types/api'
import type { SessionOut, SettingsSummary } from '~/types/settings'
import { queryKeys } from '~/queries/keys'

/** What Settings shows next to each item (docs/SETTINGS_PLAN.md S3). */
export function useSettingsSummaryQuery() {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.user.summary,
    queryFn: () => api<ApiResponse<SettingsSummary>>('/users/me/settings-summary'),
    staleTime: 30_000
  })
}

/** Where you're signed in, this device first (S1). */
export function useSessionsQuery() {
  const { api } = useApi()
  return useQuery({
    queryKey: queryKeys.user.sessions,
    queryFn: () => api<ApiResponse<SessionOut[]>>('/users/me/sessions'),
    staleTime: 15_000
  })
}

function useSessionsChanged() {
  const queryClient = useQueryClient()
  return () => {
    queryClient.invalidateQueries({ queryKey: queryKeys.user.sessions })
    queryClient.invalidateQueries({ queryKey: queryKeys.user.summary })
    queryClient.invalidateQueries({ queryKey: queryKeys.auditLogs.all })
  }
}

/** Sign out some sessions — a device's, together; never this one. */
export function useSignOutSessionsMutation() {
  const { api } = useApi()
  const changed = useSessionsChanged()
  return useMutation({
    mutationFn: (ids: string[]) =>
      api<ApiResponse<{ signed_out: number }>>('/users/me/sessions/sign-out', { method: 'POST', body: { ids } }),
    onSettled: changed
  })
}

/** Sign out every other device; this one stays signed in. */
export function useSignOutOthersMutation() {
  const { api } = useApi()
  const changed = useSessionsChanged()
  return useMutation({
    mutationFn: () => api<MessageResponse>('/users/me/revoke-sessions?others_only=true', { method: 'POST' }),
    onSettled: changed
  })
}
