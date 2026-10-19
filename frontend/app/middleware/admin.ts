import { queryKeys } from '~/queries/keys'
import { isSessionEnded } from '~/composables/useApi'

// Platform-admin gate for /admin/* pages. `is_admin` is the User-level
// superuser flag (see backend/app/models/user.py:45) — it is intentionally
// separate from the org RBAC roles (owner/admin/editor/viewer) which gate
// per-organization resources via require_org_permission on the backend.
export default defineNuxtRouteMiddleware(async () => {
  const queryClient = useQueryClient()

  try {
    const { api } = useApi()
    const res = await queryClient.ensureQueryData({
      queryKey: queryKeys.user.me,
      queryFn: () => api<{ data: { is_admin: boolean } }>('/users/me'),
      staleTime: 5 * 60_000
    })

    if (!res.data.is_admin) {
      return navigateTo('/dashboard')
    }
  } catch (err: unknown) {
    return navigateTo(isSessionEnded(err) ? '/login' : '/dashboard')
  }
})
