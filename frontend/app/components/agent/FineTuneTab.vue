<script setup lang="ts">
import {
  useDatasetsQuery, useDeleteDatasetMutation,
  useAddRunsToDatasetMutation,
  useFineTuneJobsQuery, useCancelFineTuneJobMutation,
  useApplyFineTunedModelMutation
} from '~/queries/useFineTune'

interface Props {
  agentId: string
}

const props = defineProps<Props>()
const agentId = toRef(props, 'agentId')

const toast = useToast()

// ── Queries ──────────────────────────────────────────────────
const { data: datasetsData, isLoading: datasetsLoading } = useDatasetsQuery(agentId)
const { data: jobsData, isLoading: jobsLoading } = useFineTuneJobsQuery(agentId)

const datasets = computed(() => datasetsData.value?.data ?? [])
const jobs = computed(() => jobsData.value?.data ?? [])

// ── Mutations ────────────────────────────────────────────────
const deleteDataset = useDeleteDatasetMutation(agentId)
const addRuns = useAddRunsToDatasetMutation(agentId)
const cancelJob = useCancelFineTuneJobMutation(agentId)
const applyModel = useApplyFineTunedModelMutation(agentId)

// ── Derived ──────────────────────────────────────────────────
const datasetOptions = computed(() =>
  datasets.value.map(d => ({ label: `${d.name} (${d.run_count} runs)`, value: d.id }))
)

const readyDatasets = computed(() =>
  datasets.value.filter(d => d.run_count >= FINE_TUNE_MIN_DATASET_RUNS)
)

const readyDatasetOptions = computed(() =>
  readyDatasets.value.map(d => ({ label: `${d.name} (${d.run_count} runs)`, value: d.id }))
)

// ── Modal state ─────────────────────────────────────────────
const showCreateDataset = ref(false)
const showStartJob = ref(false)

// ── Event handlers ──────────────────────────────────────────
async function onDeleteDataset(datasetId: string) {
  try {
    await deleteDataset.mutateAsync(datasetId)
    toast.add({ title: 'Dataset deleted', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to delete dataset.'), color: 'error' })
  }
}

async function onAddRuns(payload: { datasetId: string, runIds: string[] }) {
  try {
    const result = await addRuns.mutateAsync({
      datasetId: payload.datasetId,
      runIds: payload.runIds
    })
    const data = result.data
    toast.add({
      title: `Added ${data.added} run(s)`,
      description: data.skipped_duplicate ? `${data.skipped_duplicate} already in dataset` : undefined,
      color: 'success'
    })
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to add runs.'), color: 'error' })
  }
}

async function onCancelJob(jobId: string) {
  try {
    await cancelJob.mutateAsync(jobId)
    toast.add({ title: 'Job cancelled', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to cancel job.'), color: 'error' })
  }
}

async function onApplyModel(jobId: string) {
  try {
    await applyModel.mutateAsync(jobId)
    toast.add({ title: 'Fine-tuned model applied to agent', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to apply model.'), color: 'error' })
  }
}
</script>

<template>
  <div class="space-y-8">
    <!-- Info banner -->
    <UAlert
      icon="i-lucide-sparkles"
      color="info"
      title="Agent Fine-tuning"
      description="Fine-tune an OpenAI model on your agent's best runs. Rate runs with thumbs up, build a dataset, then start a fine-tuning job. Requires your own OpenAI API key (BYOK)."
    />

    <AgentFineTuneJobsList
      :jobs="jobs"
      :loading="jobsLoading"
      :has-ready-datasets="readyDatasets.length > 0"
      :cancel-pending="cancelJob.isPending.value"
      :apply-pending="applyModel.isPending.value"
      @start-job="showStartJob = true"
      @cancel-job="onCancelJob"
      @apply-model="onApplyModel"
    />

    <AgentFineTuneDatasetsList
      :agent-id="agentId"
      :datasets="datasets"
      :loading="datasetsLoading"
      :delete-pending="deleteDataset.isPending.value"
      @create="showCreateDataset = true"
      @delete="onDeleteDataset"
    />

    <AgentFineTuneRatedRunsPicker
      :agent-id="agentId"
      :dataset-options="datasetOptions"
      :has-datasets="datasets.length > 0"
      :add-pending="addRuns.isPending.value"
      @add-runs="onAddRuns"
    />

    <AgentFineTuneCreateDatasetModal
      v-model:open="showCreateDataset"
      :agent-id="agentId"
    />

    <AgentFineTuneStartJobModal
      v-model:open="showStartJob"
      :agent-id="agentId"
      :ready-dataset-options="readyDatasetOptions"
    />
  </div>
</template>
