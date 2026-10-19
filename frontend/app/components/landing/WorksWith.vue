<script setup lang="ts">
import { WORKS_WITH } from '~/utils/landing'

// S3: the models and services it really works with (utils/landing).
</script>

<template>
  <section
    aria-label="Works with"
    class="border-y border-default bg-muted/30"
  >
    <div class="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <p class="text-center text-xs font-semibold uppercase tracking-wider text-muted">
        Works with the models and tools you already use
      </p>
      <ul class="mt-6 grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-4 lg:grid-cols-8">
        <li
          v-for="item in WORKS_WITH"
          :key="item.label"
          class="flex items-center justify-center gap-2 text-muted"
        >
          <UIcon
            :name="item.icon"
            class="size-5 shrink-0"
            aria-hidden="true"
          />
          <span class="text-sm font-medium">{{ item.label }}</span>
        </li>
      </ul>
    </div>
  </section>
</template>
