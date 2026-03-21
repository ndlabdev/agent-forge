<script setup lang="ts">
import type { RatedRunItem } from '~/types/fine-tune'
import type { SelectOption } from '~/types/ui'
import { useRatedRunsQuery, useDatasetRunsQuery } from '~/queries/useFineTune'

interface Props {
  agentId: string
  datasetOptions: SelectOption[]
  hasDatasets: boolean
  addPending: boolean
}

const props = defineProps<Props>()

const emit = defineEmits<{
  addRuns: [payload: { datasetId: string, runIds: string[] }]
}>()

const agentId = toRef(props, 'agentId')

// ── Infinite query for rated runs ────────────────────────────
const {
  data: ratedData,
  isLoading: ratedLoading,
  hasNextPage,
  isFetchingNextPage,
  fetchNextPage
} = useRatedRunsQuery(agentId)

const ratedRuns = computed<RatedRunItem[]>(() =>
  ratedData.value?.pages.flatMap(p => p.data) ?? []
)

// ── Dataset selection & existing runs ────────────────────────
const selectedDatasetId = ref<string | undefined>(undefined)

const { data: existingRunsData } = useDatasetRunsQuery(agentId, selectedDatasetId)
const existingRunIdSet = computed(() => {
  const runs = existingRunsData.value?.data ?? []
  return new Set(runs.map(r => r.run_id))
})

const {
  selectedRunIdSet, newRunIds, allSelected, someSelected,
  toggleAll, toggleRun
} = useRunSelection(ratedRuns, existingRunIdSet)

function onAdd() {
  if (!selectedDatasetId.value || newRunIds.value.length === 0) return
  emit('addRuns', { datasetId: selectedDatasetId.value, runIds: newRunIds.value })
}
</script>

<template>
  <div>
    <div class="flex items-center justify-between mb-4">
      <div>
        <h3 class="text-sm font-semibold">
          Add Rated Runs to Dataset
        </h3>
        <p
          v-if="ratedRuns.length > 0"
          class="text-xs text-muted mt-0.5"
        >
          {{ ratedRuns.length }} positively-rated run(s) available
        </p>
      </div>
    </div>

    <div
      v-if="ratedLoading"
      class="space-y-2"
    >
      <USkeleton class="h-10 rounded-lg" />
      <USkeleton class="h-20 rounded-lg" />
    </div>

    <UEmpty
      v-else-if="ratedRuns.length === 0"
      icon="i-lucide-thumbs-up"
      title="No positively-rated runs"
      description="Go to a completed run and give it a thumbs up to add it as training data."
    />

    <div
      v-else
      class="space-y-3"
    >
      <UAlert
        v-if="!hasDatasets"
        icon="i-lucide-info"
        color="neutral"
        title="No datasets yet"
        description="Create a dataset first, then come back to add these rated runs."
      />

      <div
        v-if="hasDatasets"
        class="flex items-center gap-3"
      >
        <USelectMenu
          v-model="selectedDatasetId"
          :items="datasetOptions"
          value-key="value"
          placeholder="Select dataset"
          class="flex-1"
        />
        <UButton
          icon="i-lucide-plus"
          size="sm"
          :disabled="!selectedDatasetId || newRunIds.length === 0"
          :loading="addPending"
          @click="onAdd"
        >
          Add {{ newRunIds.length }} run(s)
        </UButton>
      </div>

      <!-- Run list -->
      <div class="rounded-lg border border-default overflow-hidden">
        <!-- Header with select all -->
        <div
          v-if="hasDatasets"
          class="flex items-center gap-3 px-3 py-2 bg-elevated/50 border-b border-default"
        >
          <UCheckbox
            :model-value="allSelected"
            :indeterminate="someSelected"
            @update:model-value="toggleAll"
          />
          <span class="text-xs font-medium text-muted">
            <template v-if="newRunIds.length > 0">
              {{ newRunIds.length }} new selected
            </template>
            <template v-else-if="existingRunIdSet.size > 0">
              {{ existingRunIdSet.size }} already in dataset
            </template>
            <template v-else>
              Select all
            </template>
          </span>
        </div>

        <!-- Run items -->
        <div class="max-h-96 overflow-y-auto divide-y divide-default">
          <AgentFineTuneRatedRunRow
            v-for="run in ratedRuns"
            :key="run.id"
            :run="run"
            :selected="selectedRunIdSet.has(run.id)"
            :disabled="!hasDatasets"
            :in-dataset="existingRunIdSet.has(run.id)"
            @toggle="toggleRun(run.id, $event)"
          />
        </div>

        <!-- Load more -->
        <div
          v-if="hasNextPage"
          class="flex justify-center py-3 border-t border-default"
        >
          <UButton
            variant="ghost"
            size="sm"
            :loading="isFetchingNextPage"
            @click="fetchNextPage()"
          >
            Load more runs
          </UButton>
        </div>
      </div>
    </div>
  </div>
</template>
