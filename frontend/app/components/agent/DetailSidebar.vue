<script setup lang="ts">
export interface NavItem {
  label: string
  value: string
  icon: string
  title: string
  description: string
}

const props = defineProps<{
  items: ReadonlyArray<NavItem>
  activeTab: string
  totalRuns: number
  successRate: number
  cloneCount: number
}>()

const emit = defineEmits<{
  select: [value: string]
}>()

const sidebarOpen = ref(false)

const activeItem = computed(() => props.items.find(item => item.value === props.activeTab)!)

function onSelect(value: string) {
  emit('select', value)
  sidebarOpen.value = false
}
</script>

<template>
  <!-- Mobile nav button -->
  <div class="lg:hidden pt-6 mb-4">
    <UButton
      :icon="activeItem.icon"
      :label="activeItem.label"
      color="neutral"
      variant="outline"
      trailing-icon="i-lucide-chevron-down"
      class="justify-between"
      @click="sidebarOpen = true"
    />
  </div>

  <!-- Mobile slideover (lazy body) -->
  <USlideover
    v-model:open="sidebarOpen"
    title="Navigation"
    side="left"
  >
    <template #body>
      <AgentDetailNav
        v-if="sidebarOpen"
        :items="props.items"
        :active-tab="props.activeTab"
        :total-runs="props.totalRuns"
        :success-rate="props.successRate"
        :clone-count="props.cloneCount"
        @select="onSelect"
      />
    </template>
  </USlideover>
</template>
