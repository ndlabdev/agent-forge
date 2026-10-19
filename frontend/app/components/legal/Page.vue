<script setup lang="ts">
import { BRAND } from '~/utils/brand'
import { LEGAL_COMPLETE } from '~/utils/legal'

// The frame of a legal page: title, effective date, a draft notice while the
// owner's facts are missing (utils/legal), the text, and readable type.
const props = defineProps<{ title: string, description: string, path: string }>()

const siteUrl = (useRuntimeConfig().public.siteUrl as string).replace(/\/+$/, '')
useSeoMeta({
  title: props.title,
  description: props.description,
  ogTitle: `${BRAND} ${props.title}`,
  ogDescription: props.description,
  ogImage: `${siteUrl}/og/home.png`,
  twitterCard: 'summary_large_image'
})
useHead({
  link: [{ rel: 'canonical', href: `${siteUrl}${props.path}` }],
  // Indexed only once the text is final (routeRules sends the same as a header).
  meta: [{ name: 'robots', content: LEGAL_COMPLETE ? 'index, follow' : 'noindex, follow', key: 'robots' }]
})
</script>

<template>
  <article class="legal mx-auto max-w-3xl px-4 py-14 sm:px-6 sm:py-20">
    <p
      v-if="!LEGAL_COMPLETE"
      role="note"
      class="mb-8 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-200"
    >
      <strong>Draft.</strong> This document is not yet in effect: the highlighted parts are still to be filled in.
    </p>
    <h1 class="text-4xl font-bold tracking-tight">
      {{ title }}
    </h1>
    <p class="mt-3 text-sm text-muted">
      Effective <LegalFact field="effectiveDate" />
    </p>
    <div class="legal-body mt-10">
      <slot />
    </div>
  </article>
</template>

<style>
.legal-body { line-height: 1.75; }
.legal-body h2 { margin-top: 2.5rem; font-size: 1.375rem; font-weight: 700; letter-spacing: -0.01em; scroll-margin-top: 5rem; }
.legal-body h3 { margin-top: 1.5rem; font-weight: 600; }
.legal-body p, .legal-body ul { margin-top: 0.875rem; }
.legal-body ul { list-style: disc; padding-left: 1.25rem; }
.legal-body li + li { margin-top: 0.375rem; }
.legal-body a { color: var(--ui-primary); text-decoration: underline; text-underline-offset: 2px; }
.legal-body strong { font-weight: 600; }
</style>
