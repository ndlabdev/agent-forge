import { readConsent, writeConsent, type Consent } from '~/utils/analytics'

/**
 * The visitor's analytics choice (utils/analytics), shared by the cookie
 * banner, the footer's "Cookie settings" and the analytics plugin.
 * `enabled` is false while no GA id is configured: no banner, no link.
 */
export function useConsent() {
  const gaId = useRuntimeConfig().public.gaId as string
  const consent = useState<Consent | null>('analytics-consent', () => null)
  const bannerOpen = useState('analytics-banner-open', () => false)

  /** Read the stored choice — on the client, after hydration. */
  function init() {
    consent.value = readConsent()
    bannerOpen.value = !!gaId && consent.value === null
  }

  function choose(value: Consent) {
    writeConsent(value)
    consent.value = value
    bannerOpen.value = false
  }

  return {
    enabled: !!gaId,
    consent: readonly(consent),
    bannerOpen,
    init,
    choose,
    reopen: () => { bannerOpen.value = true }
  }
}
