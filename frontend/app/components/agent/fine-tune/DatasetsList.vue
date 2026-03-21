<script setup lang="ts">
import type { DatasetOut } from '~/types/fine-tune'
import { useDatasetRunsQuery, useRemoveRunFromDatasetMutation } from '~/queries/useFineTune'

interface Props {
  agentId: string
  datasets: DatasetOut[]
  loading: boolean
  deletePending: boolean
}

const props = defineProps<Props>()

const emit = defineEmits<{
  create: []
  delete: [datasetId: string]
}>()

const toast = useToast()
const agentId = toRef(props, 'agentId')

// ── Expand / collapse dataset runs ──────────────────────────
const expandedDatasetId = ref<string | undefined>(undefined)

function toggleExpand(dsId: string) {
  expandedDatasetId.value = expandedDatasetId.value === dsId ? undefined : dsId
}

const { data: runsData, isLoading: runsLoading } = useDatasetRunsQuery(agentId, expandedDatasetId)
const datasetRuns = computed(() => runsData.value?.data ?? [])

// ── Remove run from dataset ─────────────────────────────────
const removeRun = useRemoveRunFromDatasetMutation(agentId)

async function onRemoveRun(datasetId: string, runId: string) {
  try {
    await removeRun.mutateAsync({ datasetId, runId })
    toast.add({ title: 'Run removed from dataset', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to remove run.'), color: 'error' })
  }
}

// ── Delete dataset confirm ──────────────────────────────────
const showConfirm = ref(false)
const pendingDeleteDataset = ref<DatasetOut | null>(null)

function askDelete(ds: DatasetOut) {
  pendingDeleteDataset.value = ds
  showConfirm.value = true
}

function onConfirmDelete() {
  if (!pendingDeleteDataset.value) return
  emit('delete', pendingDeleteDataset.value.id)
  showConfirm.value = false
  pendingDeleteDataset.value = null
}
</script>

<template>
  <div>
    <div class="flex items-center justify-between mb-4">
      <h3 class="text-sm font-semibold">
        Datasets
      </h3>
      <UButton
        icon="i-lucide-plus"
        size="xs"
        variant="outline"
        @click="emit('create')"
      >
        New Dataset
      </UButton>
    </div>

    <div v-if="loading">
      <USkeleton class="h-20 rounded-lg" />
    </div>

    <UEmpty
      v-else-if="datasets.length === 0"
      icon="i-lucide-database"
      title="No datasets yet"
      description="Create a dataset to collect positively-rated runs for fine-tuning."
    />

    <div
      v-else
      class="space-y-3"
    >
      <div
        v-for="ds in datasets"
        :key="ds.id"
        class="rounded-lg border border-default overflow-hidden"
      >
        <!-- Dataset header -->
        <div
          class="flex items-center justify-between p-4 cursor-pointer hover:bg-elevated/50 transition-colors"
          @click="toggleExpand(ds.id)"
        >
          <div class="flex items-center gap-2">
            <UIcon
              :name="expandedDatasetId === ds.id ? 'i-lucide-chevron-down' : 'i-lucide-chevron-right'"
              class="w-4 h-4 text-muted shrink-0"
            />
            <span class="text-sm font-medium">{{ ds.name }}</span>
            <UBadge
              color="neutral"
              variant="subtle"
              size="xs"
            >
              {{ ds.run_count }} runs
            </UBadge>
          </div>
          <UButton
            icon="i-lucide-trash-2"
            color="error"
            variant="ghost"
            size="xs"
            @click.stop="askDelete(ds)"
          />
        </div>

        <!-- Expanded runs list -->
        <AgentFineTuneDatasetRunsPanel
          v-if="expandedDatasetId === ds.id"
          :runs="datasetRuns"
          :loading="runsLoading"
          :dataset-id="ds.id"
          :remove-pending="removeRun.isPending.value"
          @remove-run="onRemoveRun"
        />
      </div>
    </div>

    <!-- Delete confirm modal -->
    <UModal v-model:open="showConfirm">
      <template #header>
        <div class="flex items-center gap-2">
          <UIcon
            name="i-lucide-trash-2"
            class="w-5 h-5 text-error"
          />
          <h3 class="text-base font-semibold">
            Delete Dataset
          </h3>
        </div>
      </template>

      <template #body>
        <p class="text-sm text-muted">
          Are you sure you want to delete <strong>{{ pendingDeleteDataset?.name }}</strong>?
          This will permanently remove all associated run links and cannot be undone.
        </p>
      </template>

      <template #footer>
        <div class="flex justify-end gap-3">
          <UButton
            color="neutral"
            variant="outline"
            @click="showConfirm = false"
          >
            Cancel
          </UButton>
          <UButton
            color="error"
            :loading="deletePending"
            @click="onConfirmDelete"
          >
            Delete
          </UButton>
        </div>
      </template>
    </UModal>
  </div>
</template>
