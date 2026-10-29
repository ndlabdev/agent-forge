<script setup lang="ts">
import { VALUES } from '~/utils/landing'

// What you get (docs/LANDING_V2_PLAN.md §4): five outcomes, each with what in
// the app does it. Two wide cards, then three — one grid on desktop, a stack
// on a phone. Keeps the #features anchor the header links to.
const TONES = [
  'bg-blue-100 text-blue-700 dark:bg-blue-500/15 dark:text-blue-300',
  'bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300',
  'bg-emerald-100 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300',
  'bg-violet-100 text-violet-700 dark:bg-violet-500/15 dark:text-violet-300',
  'bg-rose-100 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300'
]
</script>

<template>
  <section
    id="features"
    aria-labelledby="features-title"
    class="scroll-mt-20 border-y border-default bg-linear-to-b from-blue-50/50 to-violet-50/40 py-20 sm:py-28 dark:from-blue-950/30 dark:to-violet-950/25"
  >
    <div class="mx-auto max-w-6xl px-4 sm:px-6">
      <LandingSectionHeading
        id="features-title"
        eyebrow="What you get"
        title="Hand off the recurring work — without losing control"
        lead="Not another chat assistant: agents that run as part of your operations, ask before anything risky, and tell you when something is off."
      />
      <ul class="mt-14 grid gap-4 lg:grid-cols-6">
        <li
          v-for="(item, i) in VALUES"
          :key="item.id"
          class="flex flex-col rounded-2xl border border-default bg-default p-6"
          :class="i < 2 ? 'lg:col-span-3' : 'lg:col-span-2'"
        >
          <div class="flex items-center gap-3">
            <div
              class="flex size-10 shrink-0 items-center justify-center rounded-xl"
              :class="TONES[i % TONES.length]"
            >
              <UIcon
                :name="item.icon"
                class="size-5"
                aria-hidden="true"
              />
            </div>
            <p class="text-sm font-semibold text-primary">
              {{ item.eyebrow }}
            </p>
          </div>
          <h3 class="mt-4 text-lg font-semibold text-balance">
            {{ item.title }}
          </h3>
          <p class="mt-2 text-sm text-muted text-pretty">
            {{ item.text }}
          </p>
          <p class="mt-auto border-t border-default pt-4 text-xs text-toned">
            <span class="sr-only">How: </span>{{ item.how }}
          </p>
        </li>
      </ul>
    </div>
  </section>
</template>
