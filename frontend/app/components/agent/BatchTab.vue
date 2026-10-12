<script setup lang="ts">
import { useBatchRunsQuery, useBatchRunDetailQuery, useCreateBatchRunMutation, useCancelBatchRunMutation } from '~/queries/useBatchRuns'
import { useUserQuery } from '~/queries/useUser'
import { getErrorMessage } from '~/utils/error'
import { downloadJson } from '~/utils/download'

const props = defineProps<{ agentId: string }>()

const toast = useToast()
const { api } = useApi()

// Tier gate
const { data: userData } = useUserQuery()
const userTier = computed(() => userData.value?.data?.tier ?? 'free')
const tierBlocked = computed(() => userTier.value === 'free')

const agentIdGetter = () => props.agentId
const { data: batchesData, isLoading } = useBatchRunsQuery(agentIdGetter)
const createMutation = useCreateBatchRunMutation(agentIdGetter)
const cancelMutation = useCancelBatchRunMutation(agentIdGetter)

const batches = computed(() => batchesData.value?.data ?? [])

// Selected batch detail
const selectedBatchId = ref<string | null>(null)
const batchIdGetter = () => selectedBatchId.value ?? ''
const { data: detailData, refetch: refetchDetail } = useBatchRunDetailQuery(batchIdGetter)
const selectedBatch = computed(() => selectedBatchId.value ? (detailData.value?.data ?? null) : null)

// Auto-refresh running batches
const refreshInterval = ref<ReturnType<typeof setInterval>>()

watch(selectedBatchId, (id) => {
  if (refreshInterval.value) clearInterval(refreshInterval.value)
  if (!id) return
  refreshInterval.value = setInterval(() => {
    // Also a cancelled batch whose last running tasks are still finishing.
    const batch = selectedBatch.value
    if (batch && (batch.status === 'running' || batch.status === 'pending'
      || (batch.status === 'cancelled' && !batch.completed_at))) {
      refetchDetail()
    } else if (refreshInterval.value) {
      clearInterval(refreshInterval.value)
    }
  }, 3000)
})

onUnmounted(() => {
  if (refreshInterval.value) clearInterval(refreshInterval.value)
})

async function handleCreate(tasks: string[], concurrency: number) {
  try {
    const result = await createMutation.mutateAsync({ tasks, concurrency })
    selectedBatchId.value = result.data.id
    toast.add({ title: 'Batch started', description: `${tasks.length} tasks queued.`, color: 'success' })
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

async function handleExport() {
  if (!selectedBatch.value) return
  try {
    const res = await api<{ data: Record<string, unknown> }>(`/batch-runs/${selectedBatch.value.id}/export`)
    downloadJson(res.data, `batch-${selectedBatch.value.id.slice(0, 8)}.json`)
    toast.add({ title: 'Exported', color: 'success' })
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
          @cancel="handleCancel"
          @export="handleExport"
        />
      </template>

      <!-- Input + history -->
      <template v-else>
        <AgentBatchInputForm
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
