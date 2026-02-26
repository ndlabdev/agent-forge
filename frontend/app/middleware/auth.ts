const publicPaths = ['/login', '/register']

export default defineNuxtRouteMiddleware(async (to) => {
  if (publicPaths.includes(to.path)) {
    return
  }

  const { ensureToken } = useApi()

  try {
    await ensureToken()
  } catch {
    return navigateTo('/login')
  }
})
