<script setup lang="ts">
import { BRAND } from '~/utils/brand'
import { PLANS } from '~/utils/plans'
import { SESSION_HINT_COOKIE } from '~/utils/sessionHint'

// The landing page — prerendered for search engines and link previews
// (docs/LANDING_PLAN.md §3; v2 order and copy: docs/LANDING_V2_PLAN.md §5).
definePageMeta({ layout: 'marketing' })

const title = 'Put AI agents to work — and stay in control'
const description = 'Agents that answer customers, research leads and write the weekly report on their own — and ask before anything risky. You hear the moment something goes wrong.'
const siteUrl = useRuntimeConfig().public.siteUrl as string
const HERO_CHIPS = ['Claude, GPT and Gemini — or your own keys', 'Approve from your phone', 'Alerts when something breaks']

useSeoMeta({
  title,
  description,
  ogTitle: title,
  ogDescription: description,
  ogType: 'website',
  ogUrl: siteUrl,
  twitterCard: 'summary_large_image',
  twitterTitle: title,
  twitterDescription: description,
  // Drawn by scripts/make_og_images.py
  ogImage: `${siteUrl.replace(/\/+$/, '')}/og/home.png`,
  ogImageWidth: 1200,
  ogImageHeight: 630,
  ogImageAlt: `${BRAND}: put AI agents to work and stay in control — a run waiting for a person to approve an email`,
  twitterImage: `${siteUrl.replace(/\/+$/, '')}/og/home.png`
})

useHead({
  // Not the brand twice: it leads the home page's title.
  titleTemplate: `${BRAND} — %s`,
  link: [{ rel: 'canonical', href: siteUrl }],
  script: [
    // Signed in (utils/sessionHint): straight to the app, before this page is drawn.
    {
      key: 'signed-in-redirect',
      tagPosition: 'head',
      innerHTML: `if(document.cookie.split('; ').indexOf('${SESSION_HINT_COOKIE}=1')>-1)location.replace('/dashboard')`
    },
    {
      key: 'ld-organization',
      type: 'application/ld+json',
      innerHTML: JSON.stringify({
        '@context': 'https://schema.org',
        '@type': 'Organization',
        'name': BRAND,
        'url': siteUrl,
        'logo': `${siteUrl.replace(/\/+$/, '')}/icons/icon-512.png`
      })
    },
    {
      key: 'ld-software',
      type: 'application/ld+json',
      innerHTML: JSON.stringify({
        '@context': 'https://schema.org',
        '@type': 'SoftwareApplication',
        'name': BRAND,
        'applicationCategory': 'BusinessApplication',
        'operatingSystem': 'Web',
        'description': description,
        'url': siteUrl,
        'offers': PLANS.map(plan => ({
          '@type': 'Offer',
          'name': plan.name,
          'price': String(plan.priceValue),
          'priceCurrency': 'USD'
        }))
      })
    }
  ]
})
</script>

<template>
  <div>
    <!-- Hero: the work it does, the control you keep — and the product doing it -->
    <!-- Pulled up under the see-through header, so the colour starts at the very top -->
    <section class="relative -mt-16 overflow-hidden pt-16">
      <div
        aria-hidden="true"
        class="landing-aurora pointer-events-none absolute inset-0 -z-10"
      />
      <div
        aria-hidden="true"
        class="pointer-events-none absolute inset-0 -z-10 bg-[linear-gradient(to_right,var(--ui-border)_1px,transparent_1px),linear-gradient(to_bottom,var(--ui-border)_1px,transparent_1px)] bg-[size:48px_48px] opacity-40 [mask-image:radial-gradient(60%_60%_at_50%_0%,black,transparent)]"
      />
      <div class="mx-auto grid max-w-6xl items-center gap-14 px-4 pt-12 pb-20 sm:px-6 sm:pt-20 lg:grid-cols-[1.05fr_1fr] lg:pb-28">
        <div class="text-center lg:text-left">
          <p class="inline-flex items-center gap-2 rounded-full border border-default bg-default px-3 py-1 text-xs text-muted">
            <UIcon
              name="i-lucide-shield-check"
              class="size-3.5 text-primary"
            />
            Human approval built in
          </p>
          <h1 class="text-gradient-brand mt-5 text-4xl font-bold tracking-tight text-balance sm:text-5xl lg:text-6xl">
            {{ title }}
          </h1>
          <p class="mx-auto mt-6 max-w-xl text-lg text-muted text-pretty lg:mx-0">
            {{ description }}
          </p>
          <div class="mt-9 flex flex-col items-stretch gap-3 sm:flex-row sm:items-center sm:justify-center lg:justify-start">
            <UButton
              to="/register"
              size="xl"
              label="Start free — 150 credits, no card"
              trailing-icon="i-lucide-arrow-right"
              class="justify-center"
            />
            <UButton
              to="/templates"
              size="xl"
              color="neutral"
              variant="outline"
              label="Start from a template"
              class="justify-center"
            />
          </div>
          <ul
            class="mt-6 flex flex-wrap justify-center gap-x-5 gap-y-2 text-sm text-muted lg:justify-start"
            aria-label="In short"
          >
            <li
              v-for="chip in HERO_CHIPS"
              :key="chip"
              class="flex items-center gap-1.5"
            >
              <UIcon
                name="i-lucide-check"
                class="size-4 text-primary"
                aria-hidden="true"
              />
              {{ chip }}
            </li>
          </ul>
        </div>
        <LandingHeroDemo />
      </div>
    </section>

    <LandingWorksWith />
    <LandingValue />
    <LandingTemplateMarquee />
    <LandingRunLoop />
    <LandingProductTour />
    <LandingCompare />

    <LandingSecurity />
    <LandingPricing />
    <LandingFaq />

    <LandingFinalCta />
  </div>
</template>
