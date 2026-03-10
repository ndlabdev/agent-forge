export default defineNuxtRouteMiddleware(async () => {
  const { api } = useApi()

  try {
    const res = await api<{ data: { is_admin: boolean } }>('/users/me')

    if (!res.data.is_admin) {
      return navigateTo('/')
    }
  } catch {
    return navigateTo('/login')
  }
})
