<script setup lang="ts">
defineEmits<{ clear: [] }>()
</script>

<template>
  <div class="text-center py-12">
    <UIcon
      name="i-lucide-search-x"
      class="w-10 h-10 text-muted mx-auto mb-3"
    />
    <p class="text-sm font-medium">
      No runs found
    </p>
    <p class="text-xs text-muted mt-1">
      Try adjusting your filters.
    </p>
    <UButton
      variant="outline"
      color="neutral"
      size="sm"
      class="mt-4"
      @click="$emit('clear')"
    >
      Clear all filters
    </UButton>
  </div>
</template>
