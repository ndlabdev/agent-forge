<script setup lang="ts">
import { STEPS } from '~/utils/landing'

// S6: three steps — a row on desktop, a timeline on a phone (utils/landing).
</script>

<template>
  <section
    id="how-it-works"
    aria-labelledby="how-title"
    class="scroll-mt-20 mx-auto max-w-6xl px-4 py-20 sm:px-6 sm:py-28"
  >
    <LandingSectionHeading
      id="how-title"
      eyebrow="How it works"
      title="From an idea to an agent at work"
      center
    />
    <ol class="relative mt-14 grid gap-10 md:grid-cols-3 md:gap-6">
      <li
        v-for="(step, i) in STEPS"
        :key="step.title"
        class="relative flex gap-4 md:flex-col md:items-center md:text-center"
      >
        <!-- the line between steps: down on a phone, across on desktop -->
        <span
          v-if="i < STEPS.length - 1"
          aria-hidden="true"
          class="absolute left-5 top-12 h-[calc(100%-1rem)] w-px bg-default md:left-[calc(50%+2.5rem)] md:top-5 md:h-px md:w-[calc(100%-5rem)]"
        />
        <span class="relative z-10 flex size-10 shrink-0 items-center justify-center rounded-full bg-(--ui-color-primary-600) text-sm font-semibold text-white">
          {{ i + 1 }}
        </span>
        <div>
          <h3 class="flex items-center gap-2 font-semibold md:justify-center md:mt-4">
            <UIcon
              :name="step.icon"
              class="size-4 text-primary"
              aria-hidden="true"
            />
            {{ step.title }}
          </h3>
          <p class="mt-2 text-sm text-muted text-pretty md:max-w-xs">
            {{ step.text }}
          </p>
        </div>
      </li>
    </ol>
  </section>
</template>
