<script setup lang="ts">
import { BUILT_IN, FEATURES } from '~/utils/landing'

// S5: what sets it apart from a chat assistant — six differentiators, each
// with its specifics as tags — then what any agent needs, as one strip
// (utils/landing: only features that run and have been checked).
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
        eyebrow="What sets it apart"
        title="Not another chat assistant"
        lead="A chat assistant helps one person, one conversation at a time. Heedpilot runs agents as part of your operations — on their own, approved where it matters, and measured."
      />
      <ul class="mt-14 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <li
          v-for="(item, i) in FEATURES"
          :key="item.title"
          class="flex flex-col rounded-2xl border border-default bg-default p-6 transition-colors hover:border-primary/40"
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
          <ul
            class="mt-auto flex flex-wrap gap-1.5 pt-5"
            :aria-label="`${item.title}: in short`"
          >
            <li
              v-for="tag in item.tags"
              :key="tag"
              class="rounded-md bg-muted px-2 py-0.5 text-xs text-toned"
            >
              {{ tag }}
            </li>
          </ul>
        </li>
      </ul>

      <div class="mt-10 rounded-2xl border border-default bg-default/70 px-5 py-4 sm:px-6">
        <p class="text-xs font-semibold tracking-wide text-muted uppercase">
          Built in
        </p>
        <ul class="mt-3 flex flex-wrap gap-x-6 gap-y-3 text-sm">
          <li
            v-for="item in BUILT_IN"
            :key="item.label"
            class="flex items-center gap-2"
          >
            <UIcon
              :name="item.icon"
              class="size-4 shrink-0 text-primary"
              aria-hidden="true"
            />
            {{ item.label }}
          </li>
        </ul>
      </div>
    </div>
  </section>
</template>
