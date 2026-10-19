<script setup lang="ts">
// A section's eyebrow, title (h2) and lead — the same rhythm everywhere on the page.
defineProps<{
  id: string
  eyebrow?: string
  title: string
  lead?: string
  center?: boolean
}>()
</script>

<template>
  <div
    class="max-w-2xl"
    :class="center && 'mx-auto text-center'"
  >
    <p
      v-if="eyebrow"
      class="text-sm font-semibold text-primary"
    >
      {{ eyebrow }}
    </p>
    <h2
      :id="id"
      class="mt-2 text-3xl font-bold tracking-tight text-balance sm:text-4xl"
    >
      {{ title }}
    </h2>
    <p
      v-if="lead"
      class="mt-4 text-lg text-muted text-pretty"
    >
      {{ lead }}
    </p>
  </div>
</template>
