// https://nuxt.com/docs/api/configuration/nuxt-config
import { copyFileSync, mkdirSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { withMetaCsp } from './server/utils/cspPolicy'
import { deprioritizeScripts } from './server/utils/prerenderHtml'

// The prerendered public pages: their CSP is a <meta> (nitro hook below), which
// can't say frame-ancestors — so that one goes as a header, with the robots one.
const publicPage = (robots: string) => ({
  prerender: true,
  ssr: true,
  headers: { 'x-robots-tag': robots, 'content-security-policy': `frame-ancestors 'none'`, 'x-frame-options': 'DENY' }
})

// The official Gallery listings with a public page each (/templates/<slug>,
// docs/MARKETPLACE_PLAN.md MK2) — exported by backend/scripts/export_gallery.py.
const TEMPLATE_SLUGS: string[] = (JSON.parse(readFileSync(
  fileURLToPath(new URL('./app/utils/gallery-official.json', import.meta.url)), 'utf8')) as { slug: string }[])
  .map(listing => listing.slug)

// A production build bakes the public config into the prerendered pages — the
// API address the app calls after "Sign in" and the site's address (canonical,
// sitemap, link previews): say so when one is still the dev default.
if (process.env.NODE_ENV === 'production') {
  for (const name of ['NUXT_PUBLIC_API_BASE', 'NUXT_PUBLIC_SITE_URL']) {
    if (!process.env[name]) console.warn(`[nuxt.config] ${name} is not set: the prerendered pages will use the development value`)
  }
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
    '/': publicPage('index, follow'),
    '/pricing': publicPage('index, follow'),
    // Drafts until the owner's facts are in (app/utils/legal.ts).
    '/terms': publicPage('noindex, follow'),
    '/privacy': publicPage('noindex, follow'),
    '/templates': publicPage('index, follow'),
    '/templates/**': publicPage('index, follow'),
    '/sitemap.xml': { prerender: true },
    // The old marketplace became the Gallery (docs/MARKETPLACE_PLAN.md MK1).
    '/marketplace': { redirect: { to: '/gallery', statusCode: 301 } },
    '/marketplace/**': { redirect: { to: '/gallery', statusCode: 301 } },
    // The app: client-only as before, and out of search results (its shell has no meta of its own).
    '/**': { ssr: false, headers: { 'x-robots-tag': 'noindex, nofollow' } }
  },

  compatibilityDate: '2025-01-15',

  nitro: {
    // Every template page, even one no page links to yet.
    prerender: { routes: TEMPLATE_SLUGS.map(slug => `/templates/${slug}`) },
    publicAssets: [{ baseURL: '/vendor', dir: vendorDir, maxAge: 60 * 60 * 24 * 7 }],
    // Static files ship pre-compressed (brotli, gzip): served as-is when the browser accepts them.
    compressPublicAssets: { gzip: true, brotli: true },
    hooks: {
      // A prerendered page is a static file — no per-request CSP header — so its
      // policy goes in a <meta>, with the hashes of its inline scripts (server/utils/cspPolicy);
      // and its scripts load after the stylesheet (server/utils/prerenderHtml).
      'prerender:generate'(route) {
        if (!route.contents || !route.fileName?.endsWith('.html')) return
        route.contents = withMetaCsp(deprioritizeScripts(route.contents), {
          apiBase: API_BASE,
          cdnUrl: process.env.NUXT_PUBLIC_CDN_URL || '',
          gaId: process.env.NUXT_PUBLIC_GA_ID || ''
        })
      }
    }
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
