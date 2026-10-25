<script setup lang="ts">
import type { AgentFilters } from '~/types/agent'

/** Find an agent (docs/AGENTS_UI_PLAN.md §3.1): by name, whose, model, tool;
 * sorted by recent use by default (Q6). */
const { modelFilterOptions: agentModelFilterOptions } = useAIModelMaps()
const { toolFilterOptions } = useToolMaps()
const { org } = useOrgRole()

defineProps<{ total: number }>()

const filters = defineModel<AgentFilters>({ required: true })

const searchInput = ref(filters.value.search ?? '')
const searchDebounce = refDebounced(searchInput, 350)
watch(searchDebounce, (val) => {
  if ((val.trim() || undefined) !== filters.value.search) filters.value = { ...filters.value, search: val.trim() || undefined }
})
watch(() => filters.value.search, (val) => {
  if ((val ?? '') !== searchInput.value.trim()) searchInput.value = val ?? ''
})

const SORTS = [
  { label: 'Recently used', value: 'recent' },
  { label: 'Newest', value: 'newest' },
  { label: 'Name', value: 'name' },
  { label: 'Most runs', value: 'runs' }
]
const scopeItems = computed(() => [
  { label: 'All', value: 'all' },
  { label: 'Mine', value: 'personal' },
  ...(org.value ? [{ label: org.value.name, value: org.value.id }] : [])
])
const scope = computed({
  get: () => filters.value.space ?? 'all',
  set: (v: string) => updateFilter('space', v === 'all' ? undefined : v)
})

const hasFilters = computed(() =>
  !!(filters.value.search || filters.value.model || filters.value.tool || filters.value.space)
)

function updateFilter(key: keyof AgentFilters, val: string | undefined) {
  filters.value = { ...filters.value, [key]: val || undefined }
}

function clear() {
  searchInput.value = ''
  filters.value = { sort: filters.value.sort }
}
</script>

<template>
  <div class="flex flex-col gap-3">
    <div class="grid grid-cols-2 lg:grid-cols-[minmax(0,2fr)_repeat(3,minmax(0,1fr))] gap-2 items-center">
      <UInput
        v-model="searchInput"
        placeholder="Search agents"
        aria-label="Search agents"
        icon="i-lucide-search"
        class="w-full col-span-2 lg:col-span-1"
        :ui="{ base: 'placeholder:text-toned' }"
      />
      <USelect
        :model-value="filters.model"
        :items="agentModelFilterOptions"
        value-key="value"
        placeholder="All models"
        aria-label="Model"
        :ui="{ placeholder: 'text-toned' }"
        icon="i-lucide-cpu"
        class="w-full"
        @update:model-value="updateFilter('model', $event)"
      />
      <USelect
        :model-value="filters.tool"
        :items="toolFilterOptions"
        value-key="value"
        placeholder="All tools"
        aria-label="Tool"
        :ui="{ placeholder: 'text-toned' }"
        icon="i-lucide-wrench"
        class="w-full"
        @update:model-value="updateFilter('tool', $event)"
      />
      <USelect
        :model-value="filters.sort ?? 'recent'"
        :items="SORTS"
        value-key="value"
        aria-label="Sort by"
        icon="i-lucide-arrow-down-wide-narrow"
        class="w-full col-span-2 lg:col-span-1"
        @update:model-value="updateFilter('sort', $event)"
      />
    </div>
    <div class="flex flex-wrap items-center gap-2">
      <UTabs
        v-if="org"
        v-model="scope"
        :items="scopeItems"
        :content="false"
        size="sm"
        aria-label="Whose agents"
        :ui="{ trigger: 'data-[state=inactive]:text-toned' }"
      />
      <span class="text-sm text-toned">
        {{ total }} agent{{ total !== 1 ? 's' : '' }}
      </span>
      <UButton
        v-if="hasFilters"
        variant="link"
        color="neutral"
        size="sm"
        icon="i-lucide-x"
        class="ml-auto"
        label="Clear filters"
        @click="clear"
      />
    </div>
  </div>
</template>
