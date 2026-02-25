export default defineNuxtRouteMiddleware((to) => {
  const auth = useAuthStore()
  if (!auth.isLoggedIn && to.path.startsWith('/dashboard')) {
    return navigateTo('/login')
  }
})
