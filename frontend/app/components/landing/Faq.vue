<script setup lang="ts">
import { FAQ, faqJsonLd } from '~/utils/landing'

// S12: questions and answers, as <details> — the answers are in the HTML for
// search engines and readers without JS — plus the FAQPage JSON-LD.
const props = withDefaults(defineProps<{
  items?: { q: string, a: string }[]
  title?: string
}>(), {
  items: () => FAQ,
  title: 'Questions, answered'
})

useHead({
  script: [{ key: 'ld-faq', type: 'application/ld+json', innerHTML: JSON.stringify(faqJsonLd(props.items)) }]
})
</script>

<template>
  <section
    id="faq"
    aria-labelledby="faq-title"
    class="scroll-mt-20 bg-slate-50 py-20 sm:py-28 dark:bg-slate-900/40"
  >
    <div class="mx-auto max-w-3xl px-4 sm:px-6">
      <LandingSectionHeading
        id="faq-title"
        eyebrow="FAQ"
        :title="title"
        center
      />
      <div class="mt-12 divide-y divide-default border-y border-default">
        <details
          v-for="item in items"
          :key="item.q"
          class="group"
        >
          <summary class="flex min-h-14 cursor-pointer list-none items-center justify-between gap-4 py-4 text-left font-medium [&::-webkit-details-marker]:hidden">
            <span>{{ item.q }}</span>
            <UIcon
              name="i-lucide-plus"
              class="size-5 shrink-0 text-muted transition-transform group-open:rotate-45"
              aria-hidden="true"
            />
          </summary>
          <p class="pb-5 pr-9 text-muted text-pretty">
            {{ item.a }}
          </p>
        </details>
      </div>
    </div>
  </section>
</template>
