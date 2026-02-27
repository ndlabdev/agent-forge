<script setup lang="ts">
import type { AgentFilters } from '~/types/agent'

defineProps<{ total: number }>()

const filters = defineModel<AgentFilters>({ required: true })

const searchInput = ref(filters.value.search ?? '')
const searchDebounce = refDebounced(searchInput, 500)

watch(searchDebounce, (val) => {
  filters.value = { ...filters.value, search: val || undefined }
})

watch(() => filters.value.search, (val) => {
  if (!val) searchInput.value = ''
})

const hasFilters = computed(() =>
  !!(filters.value.search || filters.value.model || filters.value.tool)
)

function updateFilter(key: keyof AgentFilters, val: string | undefined) {
  filters.value = { ...filters.value, [key]: val || undefined }
}

function clear() {
  filters.value = {}
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="flex items-center gap-3 flex-wrap">
      <UInput
        v-model="searchInput"
        placeholder="Search agents..."
        icon="i-lucide-search"
        class="w-56"
      />

      <USelect
        :model-value="filters.model"
        :items="AGENT_MODEL_FILTER_OPTIONS"
        value-key="value"
        placeholder="All models"
        icon="i-lucide-cpu"
        class="w-36"
        @update:model-value="updateFilter('model', $event)"
      />

      <USelect
        :model-value="filters.tool"
        :items="TOOL_FILTER_OPTIONS"
        value-key="value"
        placeholder="All tools"
        icon="i-lucide-wrench"
        class="w-40"
        @update:model-value="updateFilter('tool', $event)"
      />

      <UButton
        v-if="hasFilters"
        variant="ghost"
        color="neutral"
        size="sm"
        icon="i-lucide-x"
        @click="clear"
      >
        Clear filters
      </UButton>

      <span class="text-sm text-muted ml-auto">
        {{ total }} agent{{ total !== 1 ? 's' : '' }}
      </span>
    </div>
  </div>
</template>
