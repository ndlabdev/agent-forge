<script setup lang="ts">
export interface SidebarStat {
  label: string
  value: string | number
  color?: string
}

defineProps<{
  items: ReadonlyArray<{
    label: string
    value: string
    icon: string
  }>
  activeTab: string
  stats: ReadonlyArray<SidebarStat>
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
    <div
      v-for="stat in stats"
      :key="stat.label"
      class="flex items-center justify-between"
    >
      <span class="text-xs text-muted">{{ stat.label }}</span>
      <span
        class="text-xs font-semibold tabular-nums"
        :class="stat.color"
      >
        {{ stat.value }}
      </span>
    </div>
  </div>
</template>
