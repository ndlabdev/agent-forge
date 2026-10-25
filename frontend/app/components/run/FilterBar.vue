<script setup lang="ts">
import type { RunFilters } from '~/types/run'
import type { StatusOption } from '~/types/ui'

const { modelFilterOptions } = useAIModelMaps()

defineProps<{ statusOptions: StatusOption[] }>()

const filters = defineModel<RunFilters>({ required: true })

const hasAdvancedFilters = computed(() =>
  !!(filters.value.agent || filters.value.model || filters.value.datePreset)
)

function updateFilter(key: keyof RunFilters, val: string | undefined) {
  filters.value = { ...filters.value, [key]: val || undefined }
}

function clear() {
  filters.value = {}
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <!-- Status pills -->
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
    </div>

    <!-- Advanced filters -->
    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 items-center">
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

      <UButton
        v-if="hasAdvancedFilters"
        variant="ghost"
        color="neutral"
        size="sm"
        icon="i-lucide-x"
        class="w-fit"
        @click="clear"
      >
        Clear filters
      </UButton>
    </div>
  </div>
</template>
