<script setup lang="ts">
import { BRAND } from '~/utils/brand'
import { PLANS } from '~/utils/plans'
import { SESSION_HINT_COOKIE } from '~/utils/sessionHint'

// The landing page — prerendered for search engines and link previews
// (docs/LANDING_PLAN.md §3: S1–S14, without S11 until there are real reviews).
definePageMeta({ layout: 'marketing' })

const title = 'AI agents you can trust in production'
const description = 'Build agents with tools, knowledge and memory, run them on schedules, webhooks or your website — and approve anything risky from your phone.'
const siteUrl = useRuntimeConfig().public.siteUrl as string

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
  ogImageAlt: `${BRAND}: AI agents you can trust in production — a run waiting for a person to approve an email`,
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
    <!-- S2 Hero: what it is, for whom, why trust it — and the product doing it -->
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
              to="#how-it-works"
              size="xl"
              color="neutral"
              variant="outline"
              label="See how it works"
              class="justify-center"
            />
          </div>
          <p class="mt-6 text-sm text-muted">
            Works with Claude, GPT and Gemini — or your own API keys.
          </p>
        </div>
        <LandingHeroDemo />
      </div>
    </section>

    <LandingWorksWith />
    <LandingProblems />
    <LandingFeatures />
    <LandingHowItWorks />
    <LandingDeepDives />
    <LandingUseCases />

    <LandingSecurity />
    <LandingPricing />
    <LandingFaq />

    <LandingFinalCta />
  </div>
</template>
