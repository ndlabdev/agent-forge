<script setup lang="ts">
import type { NavGroup, SidebarStat } from '~/components/agent/DetailNav.vue'

export interface NavItem {
  label: string
  value: string
  icon: string
  group: string
  title: string
  description: string
}

const props = defineProps<{
  items: ReadonlyArray<NavItem>
  groups: ReadonlyArray<NavGroup>
  activeTab: string
  stats: ReadonlyArray<SidebarStat>
  alsoOpen?: ReadonlyArray<string>
  counts?: Readonly<Record<string, number>>
}>()

const emit = defineEmits<{
  select: [value: string]
}>()

const sidebarOpen = ref(false)

const activeItem = computed(() => props.items.find(item => item.value === props.activeTab) ?? props.items[0]!)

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
        :groups="props.groups"
        :active-tab="props.activeTab"
        :stats="props.stats"
        :also-open="props.alsoOpen"
        :counts="props.counts"
        @select="onSelect"
      />
    </template>
  </USlideover>
</template>
