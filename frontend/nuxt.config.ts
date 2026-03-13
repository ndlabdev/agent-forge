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

  devtools: {
    enabled: true
  },

  css: ['~/assets/css/main.css'],

  compatibilityDate: '2025-01-15',

  runtimeConfig: {
    public: {
      apiBase: 'http://localhost:8000/api/v1'  // overridden by NUXT_PUBLIC_API_BASE env var
    }
  },

  nuxtQuery: {
    autoImports: ['useQuery', 'useMutation', 'useQueryClient', 'useInfiniteQuery'],
    queryClientOptions: {
      defaultOptions: {
        queries: {
          staleTime: 60_000,
          retry: 1,
          refetchOnWindowFocus: false
        }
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
  }
})