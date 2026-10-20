<script setup lang="ts">
import { SECURITY } from '~/utils/landing'

// S9: how it keeps keys, data and actions safe — only what it does today (utils/landing).
// The page's one dark band, in both colour modes: it is the part to remember.
</script>

<template>
  <section
    id="security"
    aria-labelledby="security-title"
    class="scroll-mt-20 bg-[#0b1630] bg-[radial-gradient(55%_70%_at_85%_0%,rgb(59_130_246/0.32),transparent_70%),radial-gradient(40%_60%_at_0%_100%,rgb(139_92_246/0.22),transparent_70%)] py-20 text-slate-100 sm:py-28 dark:border-y dark:border-white/10"
  >
    <div class="mx-auto max-w-6xl px-4 sm:px-6">
      <LandingSectionHeading
        id="security-title"
        inverted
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
          <div class="flex size-10 shrink-0 items-center justify-center rounded-xl bg-white/10 text-blue-300 ring-1 ring-white/10">
            <UIcon
              :name="item.icon"
              class="size-5"
              aria-hidden="true"
            />
          </div>
          <div>
            <h3 class="font-semibold text-white sm:mt-4">
              {{ item.title }}
            </h3>
            <p class="mt-1.5 text-sm text-slate-300">
              {{ item.text }}
            </p>
          </div>
        </li>
      </ul>
    </div>
  </section>
</template>
