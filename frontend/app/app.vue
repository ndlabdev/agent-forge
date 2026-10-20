<script setup lang="ts">
import { BRAND, BRAND_TAGLINE } from '~/utils/brand'

// Global head — gives every page a sensible default title, description, and
// social meta. Pages can still override via useSeoMeta() in setup.
// See PRODUCTION_AUDIT FE-6.
useHead({
  titleTemplate: (titleChunk?: string) =>
    titleChunk ? `${titleChunk} · ${BRAND}` : `${BRAND} — ${BRAND_TAGLINE}`,
  htmlAttrs: { lang: 'en' },
  link: [
    { rel: 'icon', type: 'image/svg+xml', href: '/favicon.svg' },
    // Installable app (Add to Home Screen). iOS only delivers Web Push to an
    // installed PWA, so this is what makes approval notifications work on iPhone.
    { rel: 'manifest', href: '/manifest.webmanifest' },
    { rel: 'apple-touch-icon', href: '/icons/apple-touch-icon.png' }
  ],
  meta: [
    { charset: 'utf-8' },
    { name: 'viewport', content: 'width=device-width, initial-scale=1' },
    {
      name: 'description',
      content: 'Build, configure, and run autonomous AI agents. Multi-model, multi-turn chat, multi-step agents, and a Gallery of tested ready-made agents.'
    },
    // The app's pages stay out of search results; the marketing layout opens its own.
    { name: 'robots', content: 'noindex, nofollow', key: 'robots' },
    { name: 'theme-color', content: '#0f172a' },
    { name: 'mobile-web-app-capable', content: 'yes' },
    { name: 'apple-mobile-web-app-capable', content: 'yes' },
    { name: 'apple-mobile-web-app-title', content: BRAND },
    // Open Graph
    { property: 'og:type', content: 'website' },
    { property: 'og:site_name', content: BRAND },
    { property: 'og:title', content: `${BRAND} — ${BRAND_TAGLINE}` },
    {
      property: 'og:description',
      content: 'Build, configure, and run autonomous AI agents.'
    },
    // Twitter
    { name: 'twitter:card', content: 'summary' },
    { name: 'twitter:title', content: `${BRAND} — ${BRAND_TAGLINE}` }
  ]
})
</script>

<template>
  <UApp :tooltip="{ delayDuration: 0 }">
    <NuxtLayout>
      <NuxtPage :keepalive="{ max: 5 }" />
    </NuxtLayout>
  </UApp>
</template>
