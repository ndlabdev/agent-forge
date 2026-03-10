import { queryKeys } from '~/queries/keys'

export default defineNuxtRouteMiddleware(async () => {
  const queryClient = useQueryClient()

  try {
    // Use ensureQueryData to leverage TanStack Query cache — avoids duplicate /users/me calls
    const { api } = useApi()
    const res = await queryClient.ensureQueryData({
      queryKey: queryKeys.user.me,
      queryFn: () => api<{ data: { is_admin: boolean } }>('/users/me'),
      staleTime: 5 * 60_000
    })

    if (!res.data.is_admin) {
      return navigateTo('/')
    }
  } catch {
    return navigateTo('/login')
  }
})
