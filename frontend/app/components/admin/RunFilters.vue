<script setup lang="ts">
import { ADMIN_RUN_STATUS_OPTIONS } from '~/utils/constants'

const { modelFilterOptions } = useAIModelMaps()
const runModelOptions = computed(() => [
  { label: 'All Models', value: undefined },
  ...modelFilterOptions.value
])

const search = defineModel<string>('search', { default: '' })
const status = defineModel<string | undefined>('status')
const model = defineModel<string | undefined>('model')
const ownerEmail = defineModel<string | undefined>('ownerEmail')
const creditsMin = defineModel<number | undefined>('creditsMin')
const creditsMax = defineModel<number | undefined>('creditsMax')
const createdFrom = defineModel<string | undefined>('createdFrom')
const createdTo = defineModel<string | undefined>('createdTo')

const showAdvanced = ref(false)

const hasBasicFilters = computed(() =>
  !!search.value || status.value !== undefined || !!model.value
)

const hasAdvancedFilters = computed(() =>
  !!ownerEmail.value
  || creditsMin.value !== undefined
  || creditsMax.value !== undefined
  || !!createdFrom.value
  || !!createdTo.value
)

const hasActiveFilters = computed(() => hasBasicFilters.value || hasAdvancedFilters.value)

function clearFilters() {
  search.value = ''
  status.value = undefined
  model.value = undefined
  ownerEmail.value = undefined
  creditsMin.value = undefined
  creditsMax.value = undefined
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
        placeholder="Search by task or email..."
        class="flex-1 min-w-56"
      />
      <USelect
        :model-value="status"
        :items="ADMIN_RUN_STATUS_OPTIONS"
        value-key="value"
        placeholder="Status"
        class="w-36"
        @update:model-value="status = $event"
      />
      <USelect
        :model-value="model"
        :items="runModelOptions"
        value-key="value"
        placeholder="Model"
        class="w-44"
        @update:model-value="model = $event"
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
        @click="clearFilters"
      />
    </div>

    <!-- Advanced filters -->
    <div
      v-if="showAdvanced"
      class="space-y-3 pt-3 border-t border-default"
    >
      <!-- Row 1: Owner email -->
      <div class="flex items-center gap-3 flex-wrap">
        <UInput
          :model-value="ownerEmail"
          icon="i-lucide-mail"
          placeholder="Owner email..."
          class="flex-1 min-w-48"
          @update:model-value="ownerEmail = $event || undefined"
        />
      </div>

      <!-- Row 2: Credits range -->
      <div class="flex items-center gap-3 flex-wrap">
        <span class="text-xs text-muted font-medium w-16">Credits</span>
        <UInput
          :model-value="creditsMin"
          type="number"
          placeholder="Min"
          class="w-28"
          @update:model-value="creditsMin = $event ? Number($event) : undefined"
        />
        <span class="text-xs text-muted">to</span>
        <UInput
          :model-value="creditsMax"
          type="number"
          placeholder="Max"
          class="w-28"
          @update:model-value="creditsMax = $event ? Number($event) : undefined"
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
