<script setup lang="ts">
import { useBatchActionMutation, useBatchRunsQuery, useBatchRunDetailQuery, useCancelBatchRunMutation, useCreateBatchRunMutation, useExportBatch } from '~/queries/useBatchRuns'
import type { BatchRunCreate } from '~/types/batch-run'
import { useUserQuery } from '~/queries/useUser'
import { getErrorMessage } from '~/utils/error'

const props = defineProps<{ agentId: string, agentTools?: string[] }>()

const toast = useToast()

// Tier gate
const { data: userData } = useUserQuery()
const userTier = computed(() => userData.value?.data?.tier ?? 'free')
const tierBlocked = computed(() => userTier.value === 'free')

const agentIdGetter = () => props.agentId
const { data: batchesData, isLoading } = useBatchRunsQuery(agentIdGetter)
const createMutation = useCreateBatchRunMutation(agentIdGetter)
const cancelMutation = useCancelBatchRunMutation(agentIdGetter)
const actionMutation = useBatchActionMutation(agentIdGetter)
const { exportBatch } = useExportBatch()
const busy = computed(() => cancelMutation.isPending.value || actionMutation.isPending.value)

const batches = computed(() => batchesData.value?.data ?? [])

// Selected batch detail
const selectedBatchId = ref<string | null>(null)
const batchIdGetter = () => selectedBatchId.value ?? ''
const { data: detailData, refetch: refetchDetail } = useBatchRunDetailQuery(batchIdGetter)
const selectedBatch = computed(() => selectedBatchId.value ? (detailData.value?.data ?? null) : null)

// While the batch can still change — running, or cancelled with tasks finishing —
// look at it every few seconds (it is small; its tasks are fetched separately).
const changing = computed(() => {
  const batch = selectedBatch.value
  return !!batch && (batch.status === 'running' || batch.status === 'pending'
    || (batch.status === 'cancelled' && !batch.completed_at))
})
const refreshInterval = ref<ReturnType<typeof setInterval>>()

watch(changing, (now) => {
  if (refreshInterval.value) clearInterval(refreshInterval.value)
  refreshInterval.value = now ? setInterval(() => refetchDetail(), 3000) : undefined
}, { immediate: true })

onUnmounted(() => {
  if (refreshInterval.value) clearInterval(refreshInterval.value)
})

async function handleCreate(payload: BatchRunCreate, count: number) {
  try {
    const result = await createMutation.mutateAsync(payload)
    selectedBatchId.value = result.data.id
    toast.add({ title: 'Batch started', description: `${count} tasks queued.`, color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to create batch', description: getErrorMessage(err), color: 'error' })
  }
}

async function handleCancel() {
  if (!selectedBatchId.value) return
  try {
    await cancelMutation.mutateAsync(selectedBatchId.value)
    refetchDetail()
    toast.add({ title: 'Batch cancelled', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err), color: 'error' })
  }
}

const DONE = { resume: 'Batch resumed', retry: 'Failed tasks queued again', delete: 'Batch deleted' }

async function handleAction(action: 'resume' | 'retry' | 'delete') {
  const batchId = selectedBatchId.value
  if (!batchId) return
  try {
    // Leave the batch's page before it is deleted, so nothing asks for it afterwards.
    if (action === 'delete') selectedBatchId.value = null
    await actionMutation.mutateAsync({ batchId, action })
    toast.add({ title: DONE[action], color: 'success' })
    if (action !== 'delete') refetchDetail()
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err), color: 'error' })
  }
}

async function handleExport(format: 'csv' | 'json') {
  if (!selectedBatch.value) return
  try {
    await exportBatch(selectedBatch.value.id, format)
  } catch (err: unknown) {
    toast.add({ title: 'Export failed', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <!-- Tier gate -->
  <div
    v-if="tierBlocked"
    class="flex flex-col items-center justify-center gap-3 rounded-xl border border-default bg-muted/20 p-8 text-center"
  >
    <UIcon
      name="i-lucide-lock"
      class="size-8 text-muted"
    />
    <div>
      <p class="text-sm font-semibold">
        Upgrade to Pro
      </p>
      <p class="text-xs text-muted mt-1">
        Run your agent with multiple inputs at once.
      </p>
    </div>
    <UButton
      to="/settings/billing"
      size="sm"
      color="primary"
    >
      View Plans
    </UButton>
  </div>

  <div
    v-else
    class="space-y-4 pb-2"
  >
    <!-- Loading -->
    <div
      v-if="isLoading"
      class="space-y-4"
    >
      <USkeleton class="h-64 rounded-xl" />
    </div>

    <template v-else>
      <!-- Viewing batch detail -->
      <template v-if="selectedBatch">
        <div class="flex items-center gap-2 mb-2">
          <UButton
            icon="i-lucide-arrow-left"
            size="xs"
            variant="ghost"
            color="neutral"
            @click="selectedBatchId = null"
          />
          <span class="text-xs text-muted">Back to batch list</span>
        </div>
        <AgentBatchResultsTable
          :batch="selectedBatch"
          :busy="busy"
          @cancel="handleCancel"
          @resume="handleAction('resume')"
          @retry="handleAction('retry')"
          @remove="handleAction('delete')"
          @export="handleExport"
        />
      </template>

      <!-- Input + history -->
      <template v-else>
        <AgentBatchInputForm
          :agent-id="agentId"
          :agent-tools="agentTools"
          :loading="createMutation.isPending.value"
          @submit="handleCreate"
        />

        <!-- History -->
        <div
          v-if="batches.length"
          class="space-y-2"
        >
          <div class="flex items-center gap-2 px-1">
            <h3 class="text-sm font-semibold">
              Previous Batches
            </h3>
            <UBadge
              color="neutral"
              variant="subtle"
              size="xs"
            >
              {{ batches.length }}
            </UBadge>
          </div>
          <AgentBatchHistoryList
            :batches="batches"
            @select="selectedBatchId = $event"
          />
        </div>
      </template>
    </template>
  </div>
</template>
