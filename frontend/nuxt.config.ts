// https://nuxt.com/docs/api/configuration/nuxt-config
import { copyFileSync, mkdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

// Libraries that run inside artifact sandboxes are served from this origin
// (/vendor/...), never a CDN. Only the one bundle needed is copied, not the
// package's 80 MB dist.
const vendorDir = fileURLToPath(new URL('./node_modules/.cache/af-vendor', import.meta.url))
mkdirSync(`${vendorDir}/mermaid`, { recursive: true })
copyFileSync(
  fileURLToPath(new URL('./node_modules/mermaid/dist/mermaid.min.js', import.meta.url)),
  `${vendorDir}/mermaid/mermaid.min.js`
)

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

  ssr: false,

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
        { 'http-equiv': 'Content-Security-Policy', 'content': 'frame-src \'self\'' }
      ]
    }
  },

  css: ['~/assets/css/main.css'],

  runtimeConfig: {
    public: {
      apiBase: 'http://localhost:8000/api/v1', // overridden by NUXT_PUBLIC_API_BASE env var
      cdnUrl: '' // overridden by NUXT_PUBLIC_CDN_URL env var in production
    }
  },

  compatibilityDate: '2025-01-15',

  nitro: {
    publicAssets: [{ baseURL: '/vendor', dir: vendorDir, maxAge: 60 * 60 * 24 * 7 }]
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
