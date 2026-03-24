// https://nuxt.com/docs/api/configuration/nuxt-config
export default defineNuxtConfig({
  modules: [
    '@nuxt/ui',
    '@peterbud/nuxt-query',
    '@vueuse/nuxt',
    '@nuxt/eslint',
    'nuxt-charts',
    '@nuxtjs/mdc'
  ],

  ssr: false,

  imports: {
    dirs: ['queries']
  },

  devtools: {
    enabled: true
  },

  css: ['~/assets/css/main.css'],

  runtimeConfig: {
    public: {
      apiBase: 'http://localhost:8000/api/v1', // overridden by NUXT_PUBLIC_API_BASE env var
      cdnUrl: '' // overridden by NUXT_PUBLIC_CDN_URL env var in production
    }
  },

  $production: {
    app: {
      cdnURL: process.env.NUXT_PUBLIC_CDN_URL || ''
    }
  },

  compatibilityDate: '2025-01-15',

  eslint: {
    config: {
      stylistic: {
        commaDangle: 'never',
        braceStyle: '1tbs'
      }
    }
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
