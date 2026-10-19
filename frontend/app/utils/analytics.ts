// Google Analytics 4 with Consent Mode v2, basic mode (docs/LANDING_PLAN.md
// §11, decision 8): nothing from Google loads until the visitor accepts
// analytics cookies in the banner, and only the public pages are measured —
// never the app, whose URLs carry ids. Off entirely while
// NUXT_PUBLIC_GA_ID is empty.
//
// In GA4 admin, turn off Enhanced measurement → "Page changes based on browser
// history events": page views are sent here, for public pages only.

export const CONSENT_COOKIE = 'hp_consent'
export type Consent = 'granted' | 'denied'

/** The public pages: the only ones analytics measures. */
const PUBLIC_PATHS = ['/', '/pricing', '/privacy', '/terms', '/login', '/register', '/forgot-password']

export function isPublicPath(path: string): boolean {
  return PUBLIC_PATHS.includes(path.replace(/\/+$/, '') || '/')
}

const SIX_MONTHS = 60 * 60 * 24 * 182

export function readConsent(): Consent | null {
  if (typeof document === 'undefined') return null
  const match = document.cookie.match(new RegExp(`(?:^|; )${CONSENT_COOKIE}=(granted|denied)`))
  return (match?.[1] as Consent | undefined) ?? null
}

export function writeConsent(value: Consent): void {
  const secure = location.protocol === 'https:' ? '; Secure' : ''
  document.cookie = `${CONSENT_COOKIE}=${value}; Path=/; Max-Age=${SIX_MONTHS}; SameSite=Lax${secure}`
}

type Gtag = (...args: unknown[]) => void
declare global {
  interface Window { dataLayer?: unknown[], gtag?: Gtag }
}

let loaded = false

/** Load gtag.js — called only once the visitor has granted consent. */
export function loadAnalytics(gaId: string): void {
  if (loaded || !/^G-[A-Z0-9]+$/.test(gaId)) return
  loaded = true
  window.dataLayer = window.dataLayer || []
  // gtag must push the `arguments` object itself — that is what gtag.js reads.
  window.gtag = function gtag() {
    // eslint-disable-next-line prefer-rest-params
    window.dataLayer!.push(arguments)
  }
  window.gtag('consent', 'default', {
    ad_storage: 'denied',
    ad_user_data: 'denied',
    ad_personalization: 'denied',
    analytics_storage: 'denied'
  })
  window.gtag('consent', 'update', { analytics_storage: 'granted' })
  window.gtag('js', new Date())
  window.gtag('config', gaId, { send_page_view: false })
  const script = document.createElement('script')
  script.async = true
  script.src = `https://www.googletagmanager.com/gtag/js?id=${gaId}`
  document.head.appendChild(script)
}

export function trackPageView(path: string): void {
  if (!loaded || !isPublicPath(path)) return
  window.gtag?.('event', 'page_view', { page_path: path, page_location: location.href, page_title: document.title })
}

/** Consent withdrawn: stop measuring and remove Google's cookies. */
export function stopAnalytics(): void {
  if (loaded) window.gtag?.('consent', 'update', { analytics_storage: 'denied' })
  const host = location.hostname
  const domains = ['', host, `.${host}`, `.${host.split('.').slice(-2).join('.')}`]
  for (const name of document.cookie.split('; ').map(c => c.split('=')[0] ?? '')) {
    if (name !== '_ga' && !name.startsWith('_ga_')) continue
    for (const domain of domains) {
      document.cookie = `${name}=; Path=/; Max-Age=0${domain ? `; Domain=${domain}` : ''}`
    }
  }
}
