<script setup lang="ts">
const actions = [
  {
    label: 'New Agent',
    icon: 'i-lucide-plus',
    to: '/agents/new',
    color: 'primary' as const
  },
  {
    label: 'Browse Templates',
    icon: 'i-lucide-layout-template',
    to: '/agents/new',
    color: 'neutral' as const
  },
  {
    label: 'Run History',
    icon: 'i-lucide-history',
    to: '/runs',
    color: 'neutral' as const
  },
  {
    label: 'Analytics',
    icon: 'i-lucide-bar-chart-2',
    to: '/analytics',
    color: 'neutral' as const
  }
]
</script>

<template>
  <div class="flex flex-wrap gap-2">
    <UButton
      v-for="action in actions"
      :key="action.to + action.label"
      :to="action.to"
      :icon="action.icon"
      :label="action.label"
      :color="action.color"
      :variant="action.color === 'primary' ? 'solid' : 'subtle'"
      size="sm"
    />
  </div>
</template>
