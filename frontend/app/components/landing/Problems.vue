<script setup lang="ts">
import { PROBLEMS } from '~/utils/landing'

// S4: the problem, then what changes (utils/landing).
</script>

<template>
  <section
    aria-labelledby="problems-title"
    class="mx-auto max-w-6xl px-4 py-20 sm:px-6 sm:py-28"
  >
    <LandingSectionHeading
      id="problems-title"
      eyebrow="Why Heedpilot"
      title="Agents are easy to start — hard to trust"
      lead="The demo works. Then it meets real customers, real money and a real team."
      center
    />
    <ul class="mt-14 grid gap-6 md:grid-cols-3">
      <li
        v-for="item in PROBLEMS"
        :key="item.icon"
        class="flex flex-col rounded-2xl border border-default bg-default p-6"
      >
        <p class="text-sm text-muted">
          <span class="font-semibold text-default">The problem.</span> {{ item.problem }}
        </p>
        <div class="my-5 h-px bg-default" />
        <div class="flex gap-3">
          <UIcon
            :name="item.icon"
            class="mt-0.5 size-5 shrink-0 text-primary"
            aria-hidden="true"
          />
          <p class="text-sm">
            {{ item.answer }}
          </p>
        </div>
      </li>
    </ul>
  </section>
</template>
