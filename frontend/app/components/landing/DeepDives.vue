<script setup lang="ts">
import { DEEP_DIVES } from '~/utils/landing'
import Trust from './visual/Trust.vue'
import Quality from './visual/Quality.vue'
import Team from './visual/Team.vue'
import Ship from './visual/Ship.vue'

// S7: four closer looks — words and a picture, alternating sides on desktop,
// the picture under the words on a phone (utils/landing).
const VISUALS = { trust: Trust, quality: Quality, team: Team, ship: Ship } as const
</script>

<template>
  <section
    aria-label="A closer look"
    class="bg-slate-50 dark:bg-slate-900/40"
  >
    <div class="mx-auto max-w-6xl space-y-24 px-4 py-20 sm:px-6 sm:py-28">
      <article
        v-for="(dive, i) in DEEP_DIVES"
        :key="dive.id"
        :aria-labelledby="`dive-${dive.id}`"
        class="grid items-center gap-10 lg:grid-cols-2 lg:gap-16"
      >
        <div :class="i % 2 === 1 && 'lg:order-2'">
          <LandingSectionHeading
            :id="`dive-${dive.id}`"
            :eyebrow="dive.eyebrow"
            :title="dive.title"
          />
          <ul class="mt-6 space-y-4">
            <li
              v-for="point in dive.points"
              :key="point"
              class="flex gap-3 text-muted"
            >
              <UIcon
                name="i-lucide-circle-check"
                class="mt-0.5 size-5 shrink-0 text-primary"
                aria-hidden="true"
              />
              <span class="text-pretty">{{ point }}</span>
            </li>
          </ul>
        </div>
        <component
          :is="VISUALS[dive.id as keyof typeof VISUALS]"
          :class="i % 2 === 1 && 'lg:order-1'"
        />
      </article>
    </div>
  </section>
</template>
