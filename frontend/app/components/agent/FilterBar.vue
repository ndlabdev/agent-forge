<script setup lang="ts">
import type { AgentFilters } from '~/types/agent'

const { modelFilterOptions: agentModelFilterOptions } = useAIModelMaps()
const { toolFilterOptions } = useToolMaps()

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
    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-[1fr_auto_auto_auto_auto] gap-3 items-center">
      <UInput
        v-model="searchInput"
        placeholder="Search agents..."
        aria-label="Search agents"
        icon="i-lucide-search"
        class="w-full"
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

      <UButton
        v-if="hasFilters"
        variant="ghost"
        color="neutral"
        size="sm"
        icon="i-lucide-x"
        class="w-fit"
        @click="clear"
      >
        Clear filters
      </UButton>

      <span class="text-sm text-muted sm:ml-auto">
        {{ total }} agent{{ total !== 1 ? 's' : '' }}
      </span>
    </div>
  </div>
</template>
