// https://nuxt.com/docs/api/configuration/nuxt-config
import { copyFileSync, mkdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

// A production build bakes the site's address into the prerendered public
// pages (canonical, sitemap, link previews): say so when it is still the dev one.
if (process.env.NODE_ENV === 'production' && !process.env.NUXT_PUBLIC_SITE_URL) {
  console.warn('[nuxt.config] NUXT_PUBLIC_SITE_URL is not set: the prerendered pages will point to http://localhost:3000')
}

// Libraries that run inside artifact sandboxes are served from this origin
// (/vendor/...), never a CDN. Only the one bundle needed is copied, not the
// package's 80 MB dist.
const vendorDir = fileURLToPath(new URL('./node_modules/.cache/af-vendor', import.meta.url))
mkdirSync(`${vendorDir}/mermaid`, { recursive: true })
copyFileSync(
  fileURLToPath(new URL('./node_modules/mermaid/dist/mermaid.min.js', import.meta.url)),
  `${vendorDir}/mermaid/mermaid.min.js`
)

// Where the app reaches the API (NUXT_PUBLIC_API_BASE, as runtimeConfig.public.apiBase).
const API_BASE = process.env.NUXT_PUBLIC_API_BASE || 'http://localhost:8000/api/v1'
// The widget's chat page, when the API is on another origin (else 'self' covers it).
const WIDGET_EMBED = /^https?:\/\//.test(API_BASE) ? `${API_BASE.replace(/\/+$/, '')}/widget/embed/` : ''

export default defineNuxtConfig({
  modules: [
    '@nuxt/ui',
    '@peterbud/nuxt-query',
    '@vueuse/nuxt',
    '@nuxt/eslint',
    'nuxt-charts',
    '@nuxtjs/mdc'
  ],

  $production: {
    app: {
      cdnURL: process.env.NUXT_PUBLIC_CDN_URL || ''
    }
  },

  // Hybrid (docs/LANDING_PLAN.md §2.2): the marketing pages are prerendered —
  // full HTML for search engines and link previews — and everything else stays
  // a client-only app, exactly as before.
  ssr: true,

  imports: {
    dirs: ['queries']
  },

  devtools: {
    enabled: true
  },

  app: {
    head: {
      meta: [
        // Frames may only show this origin's pages: an agent-made page in the
        // artifact sandbox can't navigate itself to another site (CSP inside
        // the frame can't stop that — navigation would carry data out in the URL).
        // The one other page allowed: the widget's chat page, for the Widget
        // tab's preview — that path only, not the whole API.
        { 'http-equiv': 'Content-Security-Policy', 'content': `frame-src 'self' ${WIDGET_EMBED}`.trim() }
      ]
    }
  },

  css: ['~/assets/css/main.css'],

  runtimeConfig: {
    public: {
      apiBase: 'http://localhost:8000/api/v1', // overridden by NUXT_PUBLIC_API_BASE env var
      cdnUrl: '', // overridden by NUXT_PUBLIC_CDN_URL env var in production
      // The public site's address — canonical links, sitemap, link previews (NUXT_PUBLIC_SITE_URL).
      siteUrl: 'http://localhost:3000',
      // Google Analytics 4 measurement id (NUXT_PUBLIC_GA_ID, G-…); empty = no analytics, no banner (utils/analytics).
      gaId: ''
    }
  },

  // (`ssr: true` said again on each public page: '/**' matches them too, and the
  // more specific rule wins only for what it sets.)
  routeRules: {
    '/': { prerender: true, ssr: true, headers: { 'x-robots-tag': 'index, follow' } },
    '/pricing': { prerender: true, ssr: true, headers: { 'x-robots-tag': 'index, follow' } },
    // Drafts until the real text is in (docs/LANDING_PLAN.md §11.6).
    '/terms': { prerender: true, ssr: true, headers: { 'x-robots-tag': 'noindex, follow' } },
    '/privacy': { prerender: true, ssr: true, headers: { 'x-robots-tag': 'noindex, follow' } },
    '/sitemap.xml': { prerender: true },
    // The app: client-only as before, and out of search results (its shell has no meta of its own).
    '/**': { ssr: false, headers: { 'x-robots-tag': 'noindex, nofollow' } }
  },

  compatibilityDate: '2025-01-15',

  nitro: {
    publicAssets: [{ baseURL: '/vendor', dir: vendorDir, maxAge: 60 * 60 * 24 * 7 }],
    // Static files ship pre-compressed (brotli, gzip): served as-is when the browser accepts them.
    compressPublicAssets: { gzip: true, brotli: true }
  },

  eslint: {
    config: {
      stylistic: {
        commaDangle: 'never',
        braceStyle: '1tbs'
      }
    }
  },

  // Icons ship with the app: bundled into the client and served by this server —
  // never fetched from the public Iconify API (a third-party request on every
  // page, and blocked by the CSP). The endpoint is outside /api/*, which the
  // production proxy sends to the backend.
  icon: {
    provider: 'server',
    localApiEndpoint: '/_nuxt_icon',
    fallbackToApi: false,
    serverBundle: { collections: ['lucide', 'simple-icons'] },
    clientBundle: { scan: true, sizeLimitKb: 1024 }
  },

  nuxtQuery: {
    autoImports: ['useQuery', 'useMutation', 'useQueryClient', 'useInfiniteQuery'],
    queryClientOptions: {
      defaultOptions: {
        queries: {
          staleTime: 2 * 60_000,
          retry: 1,
          refetchOnWindowFocus: false
        }
      }
    }
  }
})
