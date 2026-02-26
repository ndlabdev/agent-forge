export default defineNuxtRouteMiddleware(async () => {
  const { accessToken, user, fetchMe } = useAuth()

  if (!accessToken.value) {
    return navigateTo('/login')
  }

  if (!user.value) {
    try {
      await fetchMe()
    } catch {
      return navigateTo('/login')
    }
  }
})
