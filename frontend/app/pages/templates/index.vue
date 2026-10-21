<script setup lang="ts">
import { BRAND } from '~/utils/brand'
import { PUBLIC_LISTINGS } from '~/utils/galleryPublic'

// /templates — the official Gallery, public and prerendered
// (docs/MARKETPLACE_PLAN.md MK2). Each card opens its own page.
definePageMeta({ layout: 'marketing' })

const title = 'AI agent templates'
const description = `${PUBLIC_LISTINGS.length} ready-made AI agents and prompts, written by ${BRAND} and tried on real runs: research, support, sales, operations, engineering, content and data.`
const siteUrl = (useRuntimeConfig().public.siteUrl as string).replace(/\/+$/, '')
const url = `${siteUrl}/templates`

useSeoMeta({
  title,
  description,
  ogTitle: `${BRAND} — ${title}`,
  ogDescription: description,
  ogType: 'website',
  ogUrl: url,
  ogImage: `${siteUrl}/og/home.png`,
  ogImageWidth: 1200,
  ogImageHeight: 630,
  ogImageAlt: `${BRAND}: AI agents you can trust in production`,
  twitterCard: 'summary_large_image',
  twitterTitle: `${BRAND} — ${title}`,
  twitterDescription: description,
  twitterImage: `${siteUrl}/og/home.png`
})

useHead({
  link: [{ rel: 'canonical', href: url }],
  script: [{
    key: 'ld-templates',
    type: 'application/ld+json',
    innerHTML: JSON.stringify([{
      '@context': 'https://schema.org',
      '@type': 'BreadcrumbList',
      'itemListElement': [
        { '@type': 'ListItem', 'position': 1, 'name': BRAND, 'item': `${siteUrl}/` },
        { '@type': 'ListItem', 'position': 2, 'name': 'Templates', 'item': url }
      ]
    }, {
      '@context': 'https://schema.org',
      '@type': 'ItemList',
      'itemListElement': PUBLIC_LISTINGS.map((l, i) => ({
        '@type': 'ListItem', 'position': i + 1, 'name': l.name, 'url': `${siteUrl}/templates/${l.slug}`
      }))
    }])
  }]
})

const shelves = GALLERY_CATEGORIES
  .map(c => ({ ...c, items: PUBLIC_LISTINGS.filter(l => l.category === c.value) }))
  .filter(c => c.items.length)
</script>

<template>
  <div class="primary-aa">
    <header class="mx-auto max-w-3xl px-4 pt-14 pb-10 text-center sm:px-6 sm:pt-20">
      <p class="text-sm font-semibold text-primary">
        Templates
      </p>
      <h1 class="mt-3 text-4xl font-bold tracking-tight text-balance text-highlighted sm:text-5xl">
        AI agents that already work
      </h1>
      <p class="mt-5 text-lg text-toned text-pretty">
        Written by {{ BRAND }} and tried on real runs — open one to see an example, what it needs and how it stays safe. Install it as your own copy —
        it asks you before anything that acts outside — then change anything.
      </p>
    </header>

    <div class="mx-auto max-w-6xl space-y-14 px-4 pb-24 sm:px-6">
      <section
        v-for="shelf in shelves"
        :key="shelf.value"
        :aria-labelledby="`shelf-${shelf.value}`"
      >
        <h2
          :id="`shelf-${shelf.value}`"
          class="flex items-center gap-2 text-xl font-semibold text-highlighted"
        >
          <UIcon
            :name="shelf.icon"
            class="size-5 text-primary"
            aria-hidden="true"
          />
          {{ shelf.label }}
        </h2>
        <ul class="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <li
            v-for="item in shelf.items"
            :key="item.slug"
            class="relative flex flex-col rounded-2xl border border-default bg-default p-5 transition hover:border-primary/60"
          >
            <div class="flex items-center gap-3">
              <div class="flex size-10 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
                <UIcon
                  :name="item.icon"
                  class="size-5"
                  aria-hidden="true"
                />
              </div>
              <div class="min-w-0">
                <h3 class="font-semibold text-highlighted">
                  <NuxtLink
                    :to="`/templates/${item.slug}`"
                    class="after:absolute after:inset-0 after:rounded-2xl focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:outline-primary"
                  >{{ item.name }}</NuxtLink>
                </h3>
                <p class="text-xs text-toned">
                  {{ KIND_LABEL[item.kind] }}
                </p>
              </div>
            </div>
            <p class="mt-3 flex-1 text-sm text-toned text-pretty">
              {{ item.summary }}
            </p>
            <p
              v-if="item.asks_before.length || item.tested"
              class="mt-3 flex flex-wrap gap-x-3 gap-y-1 text-xs text-toned"
            >
              <span
                v-if="item.asks_before.length"
                class="inline-flex items-center gap-1"
              >
                <UIcon
                  name="i-lucide-shield-check"
                  class="size-3.5 text-success"
                  aria-hidden="true"
                />Asks before {{ item.asks_before.map(toolLabel).join(', ') }}
              </span>
              <span
                v-if="item.tested"
                class="inline-flex items-center gap-1"
              >
                <UIcon
                  name="i-lucide-flask-conical"
                  class="size-3.5"
                  aria-hidden="true"
                />Tests passed {{ item.tested.passed }}/{{ item.tested.total }}
              </span>
            </p>
          </li>
        </ul>
      </section>
    </div>
  </div>
</template>
