import { isPublicPath, loadAnalytics, stopAnalytics, trackPageView } from '~/utils/analytics'

// GA4 after consent, on public pages only (utils/analytics): gtag.js is loaded
// the first time a visitor who said yes is on a public page — never in the app.
// Does nothing while NUXT_PUBLIC_GA_ID is empty.
export default defineNuxtPlugin((nuxtApp) => {
  const gaId = useRuntimeConfig().public.gaId as string
  if (!gaId) return
  const { consent, init } = useConsent()
  const router = useRouter()

  function measure(path: string) {
    if (consent.value !== 'granted' || !isPublicPath(path)) return
    loadAnalytics(gaId)
    trackPageView(path)
  }

  nuxtApp.hook('app:mounted', () => {
    init()
    watch(consent, (value, before) => {
      if (value === 'granted') measure(router.currentRoute.value.path)
      else if (value === 'denied' && before === 'granted') stopAnalytics()
    }, { immediate: true })
  })

  router.afterEach((to, from) => {
    if (to.path !== from.path) measure(to.path)
  })
})
