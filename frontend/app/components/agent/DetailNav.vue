<script setup lang="ts">
defineProps<{
  items: ReadonlyArray<{
    label: string
    value: string
    icon: string
  }>
  activeTab: string
  totalRuns: number
  successRate: number
  cloneCount: number
}>()

const emit = defineEmits<{
  select: [value: string]
}>()
</script>

<template>
  <nav class="flex-1 pb-4 lg:p-2 px-0 space-y-0.5">
    <UButton
      v-for="item in items"
      :key="item.value"
      v-memo="[activeTab === item.value]"
      :icon="item.icon"
      :label="item.label"
      :color="activeTab === item.value ? 'primary' : 'neutral'"
      :variant="activeTab === item.value ? 'soft' : 'ghost'"
      block
      class="justify-start"
      @click="emit('select', item.value)"
    />
  </nav>

  <USeparator />

  <div class="p-4 space-y-2">
    <div class="flex items-center justify-between">
      <span class="text-xs text-muted">Runs</span>
      <span class="text-xs font-semibold tabular-nums">{{ totalRuns }}</span>
    </div>
    <div class="flex items-center justify-between">
      <span class="text-xs text-muted">Success</span>
      <span class="text-xs font-semibold tabular-nums text-green-600 dark:text-green-400">{{ successRate }}%</span>
    </div>
    <div class="flex items-center justify-between">
      <span class="text-xs text-muted">Clones</span>
      <span class="text-xs font-semibold tabular-nums">{{ cloneCount }}</span>
    </div>
  </div>
</template>
