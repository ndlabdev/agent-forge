<script setup lang="ts">
import { FEATURES } from '~/utils/landing'

// S5: what an agent can do and where it runs, as a bento grid (utils/landing).
</script>

<template>
  <section
    id="features"
    aria-labelledby="features-title"
    class="scroll-mt-20 bg-muted/30 py-20 sm:py-28"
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
          v-for="item in FEATURES"
          :key="item.title"
          class="group rounded-2xl border border-default bg-default p-6 transition-colors hover:border-primary/40"
          :class="item.wide && 'lg:col-span-2'"
        >
          <div class="flex size-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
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
