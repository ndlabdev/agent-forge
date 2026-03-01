<script setup lang="ts">
defineProps<{
  title: string
  description?: string
}>()
</script>

<template>
  <div class="flex items-center justify-between">
    <div>
      <h2 class="text-xl font-semibold">
        {{ title }}
      </h2>
      <p
        v-if="description"
        class="text-sm text-muted mt-1"
      >
        {{ description }}
      </p>
    </div>
    <div>
      <slot name="actions" />
    </div>
  </div>
</template>
