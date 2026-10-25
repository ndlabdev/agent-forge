<script setup lang="ts">
import {
  ADMIN_AGENT_STATUS_OPTIONS,
  ADMIN_AGENT_VISIBILITY_OPTIONS
} from '~/utils/constants'

const { modelFilterOptions } = useAIModelMaps()
const agentModelOptions = computed(() => [
  { label: 'All Models', value: undefined },
  { label: 'Auto', value: 'auto' },
  ...modelFilterOptions.value
])

const search = defineModel<string>('search', { default: '' })
const status = defineModel<string | undefined>('status')
const visibility = defineModel<string | undefined>('visibility')
const model = defineModel<string | undefined>('model')
const ownerEmail = defineModel<string | undefined>('ownerEmail')
const runsMin = defineModel<number | undefined>('runsMin')
const runsMax = defineModel<number | undefined>('runsMax')
const createdFrom = defineModel<string | undefined>('createdFrom')
const createdTo = defineModel<string | undefined>('createdTo')

const showAdvanced = ref(false)

const hasBasicFilters = computed(() =>
  !!search.value || status.value !== undefined || visibility.value !== undefined
)

const hasAdvancedFilters = computed(() =>
  !!model.value
  || !!ownerEmail.value
  || runsMin.value !== undefined
  || runsMax.value !== undefined
  || !!createdFrom.value
  || !!createdTo.value
)

const hasActiveFilters = computed(() => hasBasicFilters.value || hasAdvancedFilters.value)

function clearFilters() {
  search.value = ''
  status.value = undefined
  visibility.value = undefined
  model.value = undefined
  ownerEmail.value = undefined
  runsMin.value = undefined
  runsMax.value = undefined
  createdFrom.value = undefined
  createdTo.value = undefined
}
</script>

<template>
  <div class="rounded-xl border border-default bg-default p-4 space-y-3">
    <!-- Primary filters -->
    <div class="flex items-center gap-3 flex-wrap">
      <UInput
        v-model="search"
        icon="i-lucide-search"
        placeholder="Search by name or description..."
        class="flex-1 min-w-56"
      />
      <USelect
        :model-value="status"
        :items="ADMIN_AGENT_STATUS_OPTIONS"
        value-key="value"
        placeholder="Status"
        aria-label="Status"
        :ui="{ placeholder: 'text-toned' }"
        class="w-36"
        @update:model-value="status = $event"
      />
      <USelect
        :model-value="visibility"
        :items="ADMIN_AGENT_VISIBILITY_OPTIONS"
        value-key="value"
        placeholder="Visibility"
        aria-label="Visibility"
        :ui="{ placeholder: 'text-toned' }"
        class="w-40"
        @update:model-value="visibility = $event"
      />

      <UButton
        :icon="showAdvanced ? 'i-lucide-chevron-up' : 'i-lucide-sliders-horizontal'"
        :label="showAdvanced ? 'Less' : 'More'"
        variant="ghost"
        color="neutral"
        size="sm"
        @click="showAdvanced = !showAdvanced"
      >
        <template
          v-if="hasAdvancedFilters && !showAdvanced"
          #trailing
        >
          <span class="size-2 rounded-full bg-primary" />
        </template>
      </UButton>

      <UButton
        v-if="hasActiveFilters"
        icon="i-lucide-x"
        label="Clear"
        variant="ghost"
        color="error"
        size="sm"
        class="primary-aa"
        @click="clearFilters"
      />
    </div>

    <!-- Advanced filters -->
    <div
      v-if="showAdvanced"
      class="space-y-3 pt-3 border-t border-default"
    >
      <!-- Row 1: Model, Owner email -->
      <div class="flex items-center gap-3 flex-wrap">
        <USelect
          :model-value="model"
          :items="agentModelOptions"
          value-key="value"
          placeholder="Model"
          class="w-44"
          @update:model-value="model = $event"
        />
        <UInput
          :model-value="ownerEmail"
          icon="i-lucide-mail"
          placeholder="Owner email..."
          class="flex-1 min-w-48"
          @update:model-value="ownerEmail = $event || undefined"
        />
      </div>

      <!-- Row 2: Runs range -->
      <div class="flex items-center gap-3 flex-wrap">
        <span class="text-xs text-muted font-medium w-16">Runs</span>
        <UInput
          :model-value="runsMin"
          type="number"
          placeholder="Min"
          class="w-28"
          @update:model-value="runsMin = $event ? Number($event) : undefined"
        />
        <span class="text-xs text-muted">to</span>
        <UInput
          :model-value="runsMax"
          type="number"
          placeholder="Max"
          class="w-28"
          @update:model-value="runsMax = $event ? Number($event) : undefined"
        />
      </div>

      <!-- Row 3: Created date range -->
      <div class="flex items-center gap-3 flex-wrap">
        <span class="text-xs text-muted font-medium w-16">Created</span>
        <UInput
          :model-value="createdFrom"
          type="date"
          class="w-40"
          @update:model-value="createdFrom = $event || undefined"
        />
        <span class="text-xs text-muted">to</span>
        <UInput
          :model-value="createdTo"
          type="date"
          class="w-40"
          @update:model-value="createdTo = $event || undefined"
        />
      </div>
    </div>
  </div>
</template>
