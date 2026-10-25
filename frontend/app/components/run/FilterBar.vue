<script setup lang="ts">
import type { RunFilters } from '~/types/run'
import type { StatusOption } from '~/types/ui'
import { SOURCE_FILTERS } from '~/utils/runs'

/** Find a run: what was asked, where it came from, the agent, the model, when;
 * then by status (docs/RUNS_UI_PLAN.md §3.1). */
const { modelFilterOptions } = useAIModelMaps()

defineProps<{ statusOptions: StatusOption[] }>()

const filters = defineModel<RunFilters>({ required: true })

// What was asked: typed freely, searched a moment later.
const search = ref(filters.value.q ?? '')
const searched = refDebounced(search, 350)
watch(searched, (q) => {
  if ((q.trim() || undefined) !== filters.value.q) filters.value = { ...filters.value, q: q.trim() || undefined }
})
watch(() => filters.value.q, (q) => {
  if ((q ?? '') !== search.value.trim()) search.value = q ?? ''
})

const SOURCES = [{ label: 'Any source', value: 'all', icon: 'i-lucide-shuffle' }, ...SOURCE_FILTERS]
const source = computed({
  get: () => filters.value.source ?? 'all',
  set: (v: string) => updateFilter('source', v === 'all' ? undefined : v)
})

const hasFilters = computed(() =>
  !!(filters.value.q || filters.value.source || filters.value.agent || filters.value.model || filters.value.datePreset)
)

function updateFilter(key: keyof RunFilters, val: string | undefined) {
  filters.value = { ...filters.value, [key]: val || undefined }
}

function clear() {
  search.value = ''
  filters.value = filters.value.schedule ? { schedule: filters.value.schedule } : {}
}
</script>

<template>
  <div class="flex flex-col gap-3">
    <div class="grid grid-cols-2 xl:grid-cols-[minmax(0,2fr)_repeat(4,minmax(0,1fr))] gap-2 items-center">
      <UInput
        v-model="search"
        icon="i-lucide-search"
        placeholder="Search what was asked"
        aria-label="Search what was asked"
        class="w-full col-span-2 xl:col-span-1"
        :ui="{ base: 'placeholder:text-toned' }"
      />
      <USelect
        v-model="source"
        :items="SOURCES"
        aria-label="Source"
        class="w-full"
      />
      <AgentSelectMenu
        :model-value="filters.agent ?? ''"
        placeholder="All agents"
        aria-label="Agent"
        icon="i-lucide-bot"
        class="w-full"
        @update:model-value="updateFilter('agent', $event)"
      />
      <USelect
        :model-value="filters.model"
        :items="modelFilterOptions"
        value-key="value"
        placeholder="All models"
        aria-label="Model"
        icon="i-lucide-cpu"
        :ui="{ placeholder: 'text-toned' }"
        class="w-full"
        @update:model-value="updateFilter('model', $event)"
      />
      <USelect
        :model-value="filters.datePreset"
        :items="DATE_FILTER_OPTIONS"
        value-key="value"
        placeholder="All time"
        aria-label="When"
        icon="i-lucide-calendar"
        :ui="{ placeholder: 'text-toned' }"
        class="w-full"
        @update:model-value="updateFilter('datePreset', $event)"
      />
    </div>

    <div class="flex items-center gap-2 flex-wrap">
      <UButton
        v-for="opt in statusOptions"
        :key="opt.label"
        size="sm"
        :variant="filters.status === opt.value ? 'outline' : 'ghost'"
        :color="filters.status === opt.value ? 'primary' : 'neutral'"
        :aria-pressed="filters.status === opt.value"
        @click="updateFilter('status', opt.value)"
      >
        {{ opt.label }}
        <UBadge
          v-if="opt.count > 0"
          color="neutral"
          variant="outline"
          size="md"
        >
          {{ opt.count }}
        </UBadge>
      </UButton>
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
