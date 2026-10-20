<script setup lang="ts">
import { FEATURES } from '~/utils/landing'

// S5: what an agent can do and where it runs, as a bento grid (utils/landing).
// Each tile's icon takes the next brand colour, so the grid isn't one blue.
const TONES = [
  'bg-blue-100 text-blue-700 dark:bg-blue-500/15 dark:text-blue-300',
  'bg-violet-100 text-violet-700 dark:bg-violet-500/15 dark:text-violet-300',
  'bg-cyan-100 text-cyan-700 dark:bg-cyan-500/15 dark:text-cyan-300',
  'bg-indigo-100 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300'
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
        eyebrow="Features"
        title="Everything an agent needs to do real work"
        lead="Tools, knowledge, memory and a person in the loop — and a way to run it wherever the work happens."
      />
      <ul class="mt-14 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <li
          v-for="(item, i) in FEATURES"
          :key="item.title"
          class="group rounded-2xl border border-default bg-default p-6 transition-colors hover:border-primary/40"
          :class="item.wide && 'lg:col-span-2'"
        >
          <div
            class="flex size-10 items-center justify-center rounded-xl"
            :class="TONES[i % TONES.length]"
          >
            <UIcon
              :name="item.icon"
              class="size-5"
              aria-hidden="true"
            />
          </div>
          <h3 class="mt-4 font-semibold">
            {{ item.title }}
          </h3>
          <p class="mt-2 text-sm text-muted text-pretty">
            {{ item.text }}
          </p>
        </li>
      </ul>
    </div>
  </section>
</template>
