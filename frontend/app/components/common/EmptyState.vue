<script setup lang="ts">
defineProps<{
  icon: string
  title: string
  description?: string
}>()
</script>

<template>
  <div class="flex flex-col items-center justify-center py-16 text-center">
    <UIcon
      :name="icon"
      class="w-12 h-12 text-muted mb-3"
    />
    <h3 class="text-base font-medium">
      {{ title }}
    </h3>
    <p
      v-if="description"
      class="text-sm text-muted mt-1"
    >
      {{ description }}
    </p>
    <div class="mt-4">
      <slot />
    </div>
  </div>
</template>
