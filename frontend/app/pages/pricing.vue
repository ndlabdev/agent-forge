<script setup lang="ts">
import { BRAND } from '~/utils/brand'
import { FAQ } from '~/utils/landing'
import { COMPARE, CREDIT_COSTS, CREDIT_OVERAGE, CREDIT_PACKS, LIST_PRICE, PLANS } from '~/utils/plans'

// /pricing — the plans in full, what a credit buys, and every difference
// between plans (docs/LANDING_PLAN.md §2.1, L3). Prerendered; the numbers
// come from utils/plans, which a backend test keeps in step with the app.
definePageMeta({ layout: 'marketing' })

const title = 'Pricing'
const priceOf = (key: string) => PLANS.find(plan => plan.key === key)!.priceValue
const description = `Start free with 150 credits. ${BRAND} Pro is $${priceOf('pro')}/month with every model; Business is $${priceOf('business')}/month for teams at scale. Compare every plan.`
const siteUrl = (useRuntimeConfig().public.siteUrl as string).replace(/\/+$/, '')
const url = `${siteUrl}/pricing`

useSeoMeta({
  title,
  description,
  ogTitle: `${BRAND} pricing`,
  ogDescription: description,
  ogType: 'website',
  ogUrl: url,
  twitterCard: 'summary_large_image',
  twitterTitle: `${BRAND} pricing`,
  twitterDescription: description,
  // Drawn by scripts/make_og_images.py
  ogImage: `${siteUrl}/og/pricing.png`,
  ogImageWidth: 1200,
  ogImageHeight: 630,
  ogImageAlt: `${BRAND} pricing: Free, Pro $${priceOf('pro')} a month, Business $${priceOf('business')} a month`,
  twitterImage: `${siteUrl}/og/pricing.png`
})

useHead({
  link: [{ rel: 'canonical', href: url }],
  script: [{
    key: 'ld-breadcrumb',
    type: 'application/ld+json',
    innerHTML: JSON.stringify({
      '@context': 'https://schema.org',
      '@type': 'BreadcrumbList',
      'itemListElement': [
        { '@type': 'ListItem', 'position': 1, 'name': BRAND, 'item': `${siteUrl}/` },
        { '@type': 'ListItem', 'position': 2, 'name': 'Pricing', 'item': url }
      ]
    })
  }]
})

const PRICING_FAQ = FAQ.filter(item => /credit|API keys|free plan|cancel|team/i.test(item.q))
const TIERS = ['free', 'pro', 'business'] as const
</script>

<template>
  <div>
    <header class="mx-auto max-w-3xl px-4 pt-14 pb-12 text-center sm:px-6 sm:pt-20">
      <p class="text-sm font-semibold text-primary">
        Pricing
      </p>
      <h1 class="mt-2 text-4xl font-bold tracking-tight text-balance sm:text-5xl">
        Start free. Upgrade when it goes to work.
      </h1>
      <p class="mt-5 text-lg text-muted text-pretty">
        Every plan has approvals, knowledge bases and schedules. Paid plans add every model, evals, more room, and the ways to ship.
      </p>
    </header>

    <LandingPricing standalone />

    <!-- What a credit buys -->
    <section
      aria-labelledby="credits-title"
      class="mx-auto max-w-6xl px-4 py-16 sm:px-6"
    >
      <div class="grid gap-10 lg:grid-cols-[1.4fr_1fr]">
        <div>
          <h2
            id="credits-title"
            class="text-2xl font-bold tracking-tight sm:text-3xl"
          >
            What a credit buys
          </h2>
          <p class="mt-3 text-muted text-pretty">
            A run costs credits by the model it uses. If a run fails or times out, its credits come back.
            Runs on your own API key use no model credits.
          </p>
          <div class="mt-6 overflow-hidden rounded-2xl border border-default">
            <table class="w-full text-left text-sm">
              <caption class="sr-only">
                Credits per run by model
              </caption>
              <thead class="bg-muted/50 text-xs tracking-wide text-muted uppercase">
                <tr>
                  <th
                    scope="col"
                    class="px-4 py-3 font-medium"
                  >
                    Per run
                  </th>
                  <th
                    scope="col"
                    class="px-4 py-3 font-medium"
                  >
                    Models
                  </th>
                  <th
                    scope="col"
                    class="hidden px-4 py-3 font-medium sm:table-cell"
                  >
                    Plans
                  </th>
                </tr>
              </thead>
              <tbody class="divide-y divide-default">
                <tr
                  v-for="row in CREDIT_COSTS"
                  :key="row.credits"
                >
                  <td class="px-4 py-3 font-semibold whitespace-nowrap tabular-nums">
                    {{ row.credits }} {{ row.credits === 1 ? 'credit' : 'credits' }}
                  </td>
                  <td class="px-4 py-3">
                    {{ row.models }}
                    <span class="mt-0.5 block text-xs text-muted sm:hidden">{{ row.plans }}</span>
                  </td>
                  <td class="hidden px-4 py-3 text-muted sm:table-cell">
                    {{ row.plans }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <p class="mt-3 text-xs text-muted">
            {{ CREDIT_OVERAGE }} {{ LIST_PRICE }} Generated images and deeper research cost more.
          </p>
        </div>
        <div>
          <h2 class="text-2xl font-bold tracking-tight sm:text-3xl">
            Need more credits?
          </h2>
          <p class="mt-3 text-muted text-pretty">
            Top up on any plan. Bought credits don’t expire.
          </p>
          <ul class="mt-6 space-y-3">
            <li
              v-for="pack in CREDIT_PACKS"
              :key="pack.credits"
              class="flex items-center justify-between rounded-xl border border-default px-4 py-3"
            >
              <span class="font-medium tabular-nums">{{ pack.credits }} credits</span>
              <span class="text-muted tabular-nums">{{ pack.price }}</span>
            </li>
          </ul>
        </div>
      </div>
    </section>

    <!-- Every difference between plans -->
    <section
      id="compare"
      aria-labelledby="compare-title"
      class="scroll-mt-20 mx-auto max-w-6xl px-4 py-16 sm:px-6"
    >
      <h2
        id="compare-title"
        class="text-2xl font-bold tracking-tight sm:text-3xl"
      >
        Compare plans
      </h2>
      <div class="mt-8 space-y-4">
        <details
          v-for="(cat, i) in COMPARE"
          :key="cat.title"
          class="group overflow-hidden rounded-2xl border border-default"
          :open="i < 2"
        >
          <summary class="flex min-h-12 cursor-pointer list-none items-center justify-between gap-4 bg-muted/40 px-4 py-3 font-semibold [&::-webkit-details-marker]:hidden">
            {{ cat.title }}
            <UIcon
              name="i-lucide-chevron-down"
              class="size-4 shrink-0 text-muted transition-transform group-open:rotate-180"
              aria-hidden="true"
            />
          </summary>
          <table class="w-full table-fixed text-sm">
            <caption class="sr-only">
              {{ cat.title }} by plan
            </caption>
            <colgroup>
              <col class="w-[40%] sm:w-1/2">
              <col
                v-for="tier in TIERS"
                :key="tier"
              >
            </colgroup>
            <thead class="text-xs text-muted">
              <tr class="border-b border-default">
                <th
                  scope="col"
                  class="px-4 py-2 text-left font-medium"
                >
                  <span class="sr-only">Feature</span>
                </th>
                <th
                  v-for="plan in PLANS"
                  :key="plan.key"
                  scope="col"
                  class="px-2 py-2 text-center font-medium"
                >
                  {{ plan.name }}
                </th>
              </tr>
            </thead>
            <tbody class="divide-y divide-default">
              <tr
                v-for="row in cat.rows"
                :key="row.label"
              >
                <th
                  scope="row"
                  class="px-4 py-3 text-left font-normal"
                  :class="row.highlight && 'font-semibold'"
                >
                  {{ row.label }}
                </th>
                <td
                  v-for="tier in TIERS"
                  :key="tier"
                  class="px-2 py-3 text-center tabular-nums"
                  :class="row[tier] === '—' ? 'text-muted' : row.highlight && 'font-semibold'"
                >
                  <span
                    v-if="row[tier] === '✓'"
                    class="inline-flex"
                  >
                    <UIcon
                      name="i-lucide-check"
                      class="size-4 text-primary"
                      aria-hidden="true"
                    />
                    <span class="sr-only">Included</span>
                  </span>
                  <span v-else-if="row[tier] === '—'">
                    <span aria-hidden="true">—</span>
                    <span class="sr-only">Not included</span>
                  </span>
                  <span v-else>{{ row[tier] }}</span>
                </td>
              </tr>
            </tbody>
          </table>
        </details>
      </div>
    </section>

    <LandingFaq
      :items="PRICING_FAQ"
      title="Pricing questions"
    />
    <LandingFinalCta />
  </div>
</template>
