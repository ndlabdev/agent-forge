<script setup lang="ts">
import { USE_CASES } from '~/utils/landing'

// S8: ready-made agents from the template catalog — a grid on desktop, a row
// to swipe on a phone (utils/landing).
</script>

<template>
  <section
    id="use-cases"
    aria-labelledby="use-cases-title"
    class="scroll-mt-20 bg-[radial-gradient(60%_50%_at_50%_0%,rgb(139_92_246/0.10),transparent_70%)] py-20 sm:py-28 dark:bg-[radial-gradient(60%_50%_at_50%_0%,rgb(139_92_246/0.16),transparent_70%)]"
  >
    <div class="mx-auto max-w-6xl px-4 sm:px-6">
      <div class="flex flex-wrap items-end justify-between gap-6">
        <LandingSectionHeading
          id="use-cases-title"
          eyebrow="Templates"
          title="Start from an agent that already works"
          lead="Pick a template, give it your context, and run it in minutes — then make it yours."
        />
        <UButton
          to="/register"
          label="Start from a template"
          color="neutral"
          variant="outline"
          trailing-icon="i-lucide-arrow-right"
        />
      </div>
      <!-- Swiped on a phone: focusable, so the keyboard can scroll it too -->
      <ul
        tabindex="0"
        aria-label="Templates"
        class="-mx-4 mt-12 flex snap-x snap-mandatory gap-4 overflow-x-auto px-4 pb-4 sm:mx-0 sm:grid sm:grid-cols-2 sm:overflow-visible sm:px-0 sm:pb-0 lg:grid-cols-3"
      >
        <li
          v-for="item in USE_CASES"
          :key="item.title"
          class="flex w-[82%] shrink-0 snap-start flex-col rounded-2xl border border-default bg-default p-6 sm:w-auto"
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
          <p class="mt-2 flex-1 text-sm text-muted text-pretty">
            {{ item.text }}
          </p>
          <ul
            class="mt-4 flex flex-wrap gap-1.5"
            aria-label="Tools it uses"
          >
            <li
              v-for="tool in item.tools"
              :key="tool"
            >
              <code class="rounded bg-muted px-1.5 py-0.5 text-xs text-muted">{{ tool }}</code>
            </li>
          </ul>
        </li>
      </ul>
    </div>
  </section>
</template>
