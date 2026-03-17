<script setup lang="ts">
import { ACTIVITY_TARGET_TYPE_LABELS } from '~/utils/activityConstants'

const targetType = defineModel<string>('targetType', { default: '' })

const TARGET_TYPE_ICONS: Record<string, string> = {
  run: 'i-lucide-play-circle',
  agent: 'i-lucide-bot',
  member: 'i-lucide-users',
  workflow: 'i-lucide-git-branch',
  custom_tool: 'i-lucide-wrench',
  knowledge_base: 'i-lucide-database',
}

const tabs = computed(() => [
  { label: 'All Activity', value: '', icon: 'i-lucide-list' },
  ...Object.entries(ACTIVITY_TARGET_TYPE_LABELS).map(([value, label]) => ({
    label,
    value,
    icon: TARGET_TYPE_ICONS[value] ?? 'i-lucide-circle',
  })),
])
</script>

<template>
  <div class="flex items-center gap-1.5 overflow-x-auto scrollbar-none">
    <UButton
      v-for="tab in tabs"
      :key="tab.value"
      size="sm"
      :icon="tab.icon"
      :variant="targetType === tab.value ? 'soft' : 'ghost'"
      :color="targetType === tab.value ? 'primary' : 'neutral'"
      class="shrink-0"
      @click="targetType = tab.value"
    >
      {{ tab.label }}
    </UButton>
  </div>
</template>
