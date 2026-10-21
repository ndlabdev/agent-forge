import { isSessionEnded } from '~/composables/useApi'
import { setSessionHint } from '~/utils/sessionHint'

const publicPaths = ['/login', '/register']

export default defineNuxtRouteMiddleware(async (to) => {
  if (publicPaths.includes(to.path)) {
    return
  }

  const { ensureToken } = useApi()

  try {
    await ensureToken()
  } catch (err: unknown) {
    // Only a session that has really ended goes back to /login. A temporary
    // failure (rate limit, server restart, network) keeps the user on the
    // page; its queries retry the refresh when they run.
    if (isSessionEnded(err)) {
      setSessionHint(false) // the landing page stops sending them here
      return navigateTo({ path: '/login', query: to.fullPath !== '/' ? { next: to.fullPath } : {} })
    }
    useToast().add({
      id: 'auth-connection',
      title: 'Connection problem',
      description: 'We couldn’t reach the server. You’re still signed in — try again in a moment.',
      color: 'warning',
      icon: 'i-lucide-wifi-off',
      duration: 30_000,
      actions: [{ label: 'Retry', icon: 'i-lucide-refresh-cw', onClick: () => reloadNuxtApp() }]
    })
  }
})
