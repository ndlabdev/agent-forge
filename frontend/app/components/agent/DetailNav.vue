<script setup lang="ts">
export interface SidebarStat {
  label: string
  value: string | number
  color?: string
}

export interface NavGroup {
  id: string
  label: string
  /** Shown open, without a toggle: what everyone needs. */
  core?: boolean
}

const props = defineProps<{
  items: ReadonlyArray<{
    label: string
    value: string
    icon: string
    group: string
  }>
  groups: ReadonlyArray<NavGroup>
  activeTab: string
  stats: ReadonlyArray<SidebarStat>
  /** Groups with something on (schedules, a widget…): shown open (docs/AGENTS_UI_PLAN.md §3.3). */
  alsoOpen?: ReadonlyArray<string>
  /** A count next to a tab (its schedules, its suites…). */
  counts?: Readonly<Record<string, number>>
}>()

const emit = defineEmits<{
  select: [value: string]
}>()

// Which of the optional groups are open — remembered across agents and visits.
const STORAGE_KEY = 'agent-nav-open-groups'
const opened = ref<string[]>([])
onMounted(() => {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '[]')
    if (Array.isArray(saved)) opened.value = saved.filter(g => typeof g === 'string')
  } catch { /* unreadable storage: start with the groups closed */ }
})

const sections = computed(() => props.groups
  .map(group => ({ ...group, items: props.items.filter(item => item.group === group.id) }))
  .filter(section => section.items.length))

// The group of the tab on screen is always open, so the tab never hides itself.
const activeGroup = computed(() => props.items.find(item => item.value === props.activeTab)?.group)

function isOpen(section: NavGroup): boolean {
  return !!section.core || section.id === activeGroup.value || opened.value.includes(section.id)
    || !!props.alsoOpen?.includes(section.id)
}

function toggle(section: NavGroup) {
  opened.value = opened.value.includes(section.id)
    ? opened.value.filter(id => id !== section.id)
    : [...opened.value, section.id]
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(opened.value))
  } catch { /* not remembered, still works */ }
}
</script>

<template>
  <nav class="flex-1 pb-4 lg:p-2 px-0 space-y-3">
    <div
      v-for="section in sections"
      :key="section.id"
      :data-testid="`agent-nav-group-${section.id}`"
    >
      <p
        v-if="section.core"
        class="px-2.5 pt-1 pb-1 text-xs font-semibold uppercase tracking-wide text-toned"
      >
        {{ section.label }}
      </p>
      <button
        v-else
        type="button"
        class="w-full flex items-center justify-between px-2.5 pt-1 pb-1 text-xs font-semibold uppercase tracking-wide text-toned hover:text-default transition-colors"
        :aria-expanded="isOpen(section)"
        @click="toggle(section)"
      >
        <span>{{ section.label }}</span>
        <UIcon
          :name="isOpen(section) ? 'i-lucide-chevron-down' : 'i-lucide-chevron-right'"
          class="size-3.5"
        />
      </button>

      <div
        v-if="isOpen(section)"
        class="space-y-0.5"
      >
        <UButton
          v-for="item in section.items"
          :key="item.value"
          :icon="item.icon"
          :label="item.label"
          :color="activeTab === item.value ? 'primary' : 'neutral'"
          :variant="activeTab === item.value ? 'soft' : 'ghost'"
          :aria-current="activeTab === item.value ? 'page' : undefined"
          block
          class="justify-start"
          @click="emit('select', item.value)"
        >
          <template
            v-if="counts?.[item.value]"
            #trailing
          >
            <span class="ml-auto text-xs tabular-nums text-toned">{{ counts[item.value] }}</span>
          </template>
        </UButton>
      </div>
    </div>
  </nav>

  <USeparator />

  <div class="p-4 space-y-2">
    <div
      v-for="stat in stats"
      :key="stat.label"
      class="flex items-center justify-between"
    >
      <span class="text-xs text-toned">{{ stat.label }}</span>
      <span
        class="text-xs font-semibold tabular-nums"
        :class="stat.color"
      >
        {{ stat.value }}
      </span>
    </div>
  </div>
</template>
