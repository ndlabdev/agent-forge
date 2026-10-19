<script setup lang="ts">
import { SECURITY } from '~/utils/landing'

// S9: how it keeps keys, data and actions safe — only what it does today (utils/landing).
</script>

<template>
  <section
    id="security"
    aria-labelledby="security-title"
    class="scroll-mt-20 bg-muted/30 py-20 sm:py-28"
  >
    <div class="mx-auto max-w-6xl px-4 sm:px-6">
      <LandingSectionHeading
        id="security-title"
        eyebrow="Security"
        title="Built for agents that touch real systems"
        lead="Your keys stay encrypted, personal data stays out of prompts, and risky actions wait for a person."
      />
      <ul class="mt-14 grid gap-x-8 gap-y-10 sm:grid-cols-2 lg:grid-cols-4">
        <li
          v-for="item in SECURITY"
          :key="item.title"
          class="flex gap-4 sm:block"
        >
          <div class="flex size-10 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <UIcon
              :name="item.icon"
              class="size-5"
              aria-hidden="true"
            />
          </div>
          <div>
            <h3 class="font-semibold sm:mt-4">
              {{ item.title }}
            </h3>
            <p class="mt-1.5 text-sm text-muted">
              {{ item.text }}
            </p>
          </div>
        </li>
      </ul>
    </div>
  </section>
</template>
