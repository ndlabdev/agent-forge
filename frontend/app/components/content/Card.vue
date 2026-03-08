<script setup lang="ts">
defineProps<{
  title: string
  description?: string
}>()
</script>

<template>
  <div class="rounded-xl border border-default bg-default">
    <div class="px-6 py-5 border-b border-default">
      <h2 class="text-base font-semibold">
        {{ title }}
      </h2>
      <p
        v-if="description"
        class="text-sm text-muted mt-1"
      >
        {{ description }}
      </p>
    </div>
    <div class="p-6">
      <slot />
    </div>
  </div>
</template>
