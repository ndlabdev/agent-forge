<script setup lang="ts">
import { BRAND } from '~/utils/brand'
import { publicListing, seoDescription } from '~/utils/galleryPublic'
import { SESSION_HINT_COOKIE } from '~/utils/sessionHint'

// /templates/<slug> — one official listing, public and prerendered
// (docs/MARKETPLACE_PLAN.md MK2): what it does, a real run, what it needs,
// and how it stays safe. Installing happens in the app (/gallery/<slug>).
definePageMeta({ layout: 'marketing' })

const route = useRoute()
const listing = publicListing(String(route.params.slug))
if (!listing) {
  throw createError({ statusCode: 404, statusMessage: 'Template not found', fatal: true })
}

const siteUrl = (useRuntimeConfig().public.siteUrl as string).replace(/\/+$/, '')
const url = `${siteUrl}/templates/${listing.slug}`
const title = listing.name.length <= 45 ? `${listing.name} — AI agent template` : listing.name
const description = seoDescription(listing)

useSeoMeta({
  title,
  description,
  ogTitle: `${listing.name} · ${BRAND}`,
  ogDescription: description,
  ogType: 'website',
  ogUrl: url,
  ogImage: `${siteUrl}/og/home.png`,
  ogImageWidth: 1200,
  ogImageHeight: 630,
  ogImageAlt: `${BRAND}: put AI agents to work — and stay in control`,
  twitterCard: 'summary_large_image',
  twitterTitle: `${listing.name} · ${BRAND}`,
  twitterDescription: description,
  twitterImage: `${siteUrl}/og/home.png`
})

useHead({
  link: [{ rel: 'canonical', href: url }],
  script: [{
    key: 'ld-template',
    type: 'application/ld+json',
    innerHTML: JSON.stringify({
      '@context': 'https://schema.org',
      '@type': 'BreadcrumbList',
      'itemListElement': [
        { '@type': 'ListItem', 'position': 1, 'name': BRAND, 'item': `${siteUrl}/` },
        { '@type': 'ListItem', 'position': 2, 'name': 'Templates', 'item': `${siteUrl}/templates` },
        { '@type': 'ListItem', 'position': 3, 'name': listing.name, 'item': url }
      ]
    })
  }]
})

// New visitors sign up and land on the install; someone signed in goes straight there.
const inApp = `/gallery/${listing.slug}`
const useHref = ref(`/register?next=${encodeURIComponent(inApp)}`)
onMounted(() => {
  if (document.cookie.split('; ').includes(`${SESSION_HINT_COOKIE}=1`)) useHref.value = inApp
})

const exampleJson = isJsonOutput(listing.example?.output ?? '')
const exampleOutput = demoteHeadings(listing.example?.output ?? '')

function formatDate(value: string) {
  return new Date(`${value}T00:00:00Z`).toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric', timeZone: 'UTC' })
}
</script>

<template>
  <div
    v-if="listing"
    class="primary-aa mx-auto max-w-5xl px-4 pt-10 pb-24 sm:px-6 sm:pt-14"
  >
    <nav
      aria-label="Breadcrumb"
      class="text-sm text-toned"
    >
      <NuxtLink
        to="/templates"
        class="hover:text-primary"
      >Templates</NuxtLink>
      <span aria-hidden="true"> / </span>
      <span>{{ CATEGORY_LABEL[listing.category] }}</span>
    </nav>

    <header class="mt-6 flex flex-col gap-5 sm:flex-row sm:items-start">
      <div class="flex size-14 shrink-0 items-center justify-center rounded-2xl bg-primary/10 text-primary">
        <UIcon
          :name="listing.icon"
          class="size-7"
          aria-hidden="true"
        />
      </div>
      <div class="min-w-0 flex-1">
        <h1 class="text-3xl font-bold tracking-tight text-highlighted sm:text-4xl">
          {{ listing.name }}
        </h1>
        <p class="mt-1 text-sm text-toned">
          {{ KIND_LABEL[listing.kind] }} · Official — written by {{ BRAND }}
        </p>
        <p class="mt-4 max-w-2xl text-lg text-default text-pretty">
          {{ listing.summary }}
        </p>
      </div>
      <div class="flex flex-col gap-2 sm:items-end">
        <UButton
          :to="useHref"
          size="lg"
          icon="i-lucide-download"
        >
          {{ listing.kind === 'prompt' ? 'Use this prompt' : 'Use this agent' }}
        </UButton>
        <p class="text-xs text-toned">
          Free to start · no card
        </p>
      </div>
    </header>

    <div class="mt-12 grid grid-cols-1 gap-10 lg:grid-cols-3">
      <div class="min-w-0 space-y-10 lg:col-span-2">
        <section aria-labelledby="what-it-does">
          <h2
            id="what-it-does"
            class="text-xl font-semibold text-highlighted"
          >
            What it does
          </h2>
          <div class="prose prose-sm mt-3 max-w-none dark:prose-invert">
            <MDC :value="listing.description" />
          </div>
        </section>

        <section
          v-if="listing.example"
          aria-labelledby="example"
        >
          <h2
            id="example"
            class="text-xl font-semibold text-highlighted"
          >
            A real run
          </h2>
          <div class="mt-3 overflow-hidden rounded-xl border border-default">
            <div class="border-b border-default bg-elevated/50 px-4 py-3">
              <p class="mb-1 text-xs font-medium uppercase tracking-wide text-toned">
                Asked
              </p>
              <p class="whitespace-pre-wrap text-sm text-highlighted">
                {{ listing.example.input }}
              </p>
            </div>
            <div
              class="example-scroll max-h-[32rem] overflow-y-auto px-4 py-3 focus-visible:outline-2 focus-visible:outline-primary"
              tabindex="0"
              role="region"
              aria-label="Example answer"
            >
              <p class="mb-1 text-xs font-medium uppercase tracking-wide text-toned">
                Answer
              </p>
              <pre
                v-if="exampleJson"
                class="whitespace-pre-wrap text-sm text-default"
              >{{ listing.example.output.trim() }}</pre>
              <div
                v-else
                class="prose prose-sm max-w-none dark:prose-invert"
              >
                <MDC :value="exampleOutput" />
              </div>
            </div>
            <p class="border-t border-default px-4 py-2 text-xs text-toned">
              Run on {{ formatDate(listing.example.date) }} with {{ listing.example.model }}<template v-if="listing.example.note">
                , {{ listing.example.note }}
              </template>. Answers vary from run to run.
            </p>
          </div>
        </section>

        <section
          v-if="listing.steps"
          aria-labelledby="steps"
        >
          <h2
            id="steps"
            class="text-xl font-semibold text-highlighted"
          >
            Its steps
          </h2>
          <ol class="mt-3 space-y-2">
            <li
              v-for="(step, i) in listing.steps"
              :key="i"
              class="rounded-xl border border-default px-4 py-3 text-sm"
            >
              <span class="font-medium text-highlighted">{{ i + 1 }}. {{ step.name }}</span>
              <span
                v-if="step.agent"
                class="text-toned"
              > — {{ step.agent }}</span>
              <span
                v-if="step.tools.length"
                class="block text-xs text-toned"
              >Tools: {{ step.tools.map(toolLabel).join(', ') }}</span>
            </li>
          </ol>
        </section>
      </div>

      <aside class="space-y-4">
        <section
          v-if="listing.kind !== 'prompt'"
          class="rounded-2xl border border-default p-5"
          aria-labelledby="needs"
        >
          <h2
            id="needs"
            class="text-sm font-semibold text-highlighted"
          >
            What it needs
          </h2>
          <ul class="mt-3 space-y-2 text-sm text-default">
            <li
              v-for="tool in listing.tools"
              :key="tool"
              class="flex items-center gap-2"
            >
              <UIcon
                name="i-lucide-wrench"
                class="size-4 text-toned"
                aria-hidden="true"
              />{{ toolLabel(tool) }}
            </li>
            <li
              v-if="!listing.tools.length"
              class="text-toned"
            >
              No tools.
            </li>
            <li
              v-if="listing.requirements.knowledge"
              class="flex items-start gap-2"
            >
              <UIcon
                name="i-lucide-database"
                class="mt-0.5 size-4 shrink-0 text-toned"
                aria-hidden="true"
              />{{ listing.requirements.knowledge }}
            </li>
          </ul>
          <p
            v-if="listing.requirements.note"
            class="mt-3 text-xs text-toned"
          >
            {{ listing.requirements.note }}
          </p>
        </section>

        <section
          v-if="listing.kind !== 'prompt'"
          class="rounded-2xl border border-default p-5"
          aria-labelledby="safety"
        >
          <h2
            id="safety"
            class="flex items-center gap-1.5 text-sm font-semibold text-highlighted"
          >
            <UIcon
              name="i-lucide-shield-check"
              class="size-4 text-success"
              aria-hidden="true"
            />Safety
          </h2>
          <p class="mt-2 text-sm text-toned">
            <template v-if="listing.asks_before.length">
              Your copy asks you before it uses <strong class="text-highlighted">{{ listing.asks_before.map(toolLabel).join(', ') }}</strong>
              — you see exactly what it wants to do, then approve or reject.
            </template>
            <template v-else>
              None of its tools act outside {{ BRAND }} — they search, read or make things inside your runs.
            </template>
          </p>
        </section>

        <section
          v-if="listing.tests"
          class="rounded-2xl border border-default p-5"
          aria-labelledby="tests"
        >
          <h2
            id="tests"
            class="text-sm font-semibold text-highlighted"
          >
            Tested
          </h2>
          <p class="mt-2 text-sm text-toned">
            Comes with {{ listing.tests }} test{{ listing.tests === 1 ? '' : 's' }} — on Pro and Business you can run them on your copy after you change it.
            <template v-if="listing.tested">
              They passed {{ listing.tested.passed }} of {{ listing.tested.total }} on {{ formatDate(listing.tested.date) }} with {{ listing.tested.model }}.
            </template>
          </p>
        </section>
      </aside>
    </div>
  </div>
</template>
