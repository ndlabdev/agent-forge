<script setup lang="ts">
import { DEEP_DIVES } from '~/utils/landing'
import Production from './visual/Production.vue'
import Quality from './visual/Quality.vue'
import Team from './visual/Team.vue'

// S7: closer looks — words and a picture, alternating sides on desktop, the
// picture under the words on a phone (utils/landing). A wide one (a real
// screenshot, too detailed for half the width) puts its points in a row and
// the picture across the page under them.
const VISUALS = { production: Production, quality: Quality, team: Team } as const
</script>

<template>
  <section
    aria-label="A closer look"
    class="bg-slate-50 dark:bg-slate-900/40"
  >
    <div class="mx-auto max-w-6xl space-y-20 px-4 py-20 sm:px-6 sm:py-24">
      <article
        v-for="(dive, i) in DEEP_DIVES"
        :key="dive.id"
        :aria-labelledby="`dive-${dive.id}`"
        class="grid items-center gap-10"
        :class="!dive.wide && 'lg:grid-cols-2 lg:gap-16'"
      >
        <div :class="!dive.wide && i % 2 === 1 && 'lg:order-2'">
          <LandingSectionHeading
            :id="`dive-${dive.id}`"
            :eyebrow="dive.eyebrow"
            :title="dive.title"
          />
          <ul
            class="mt-6 gap-4"
            :class="dive.wide ? 'grid md:grid-cols-3 md:gap-8' : 'space-y-4'"
          >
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
          :class="!dive.wide && i % 2 === 1 && 'lg:order-1'"
        />
      </article>
    </div>
  </section>
</template>
