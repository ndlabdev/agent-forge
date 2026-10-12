<script setup lang="ts">
import { useDecideApprovalMutation, useWorkflowRunPendingApprovalsQuery } from '~/queries/useApprovals'
import { getErrorMessage } from '~/utils/error'

const props = defineProps<{ workflowRunId: string }>()
const emit = defineEmits<{ decided: [] }>()

const toast = useToast()
const { data, isLoading } = useWorkflowRunPendingApprovalsQuery(() => props.workflowRunId)
const approval = computed(() => data.value?.data?.[0] ?? null)
const decideMutation = useDecideApprovalMutation()

const expiresAt = computed(() => {
  if (!approval.value) return null
  const created = new Date(approval.value.created_at).getTime()
  return new Date(created + approval.value.timeout_seconds * 1000).toLocaleString()
})

// No pending approval left (decided here or elsewhere, or expired) → the
// workflow is continuing; let the page pick it up.
watch([isLoading, approval], ([loading, current]) => {
  if (!loading && !current) emit('decided')
})

async function decide(action: 'approve' | 'reject') {
  if (!approval.value) return
  try {
    await decideMutation.mutateAsync({ id: approval.value.id, action })
    toast.add({ title: action === 'approve' ? 'Approved — the workflow continues' : 'Rejected', color: 'success' })
    emit('decided')
  } catch (err: unknown) {
    const msg = getErrorMessage(err)
    if (msg.toLowerCase().includes('already')) {
      toast.add({ title: 'Already decided', description: 'This request was decided elsewhere or has expired.', color: 'warning' })
      emit('decided')
    } else {
      toast.add({ title: 'Error', description: msg, color: 'error' })
    }
  }
}
</script>

<template>
  <div
    class="rounded-xl border border-orange-300/60 dark:border-orange-800/60 bg-orange-50/50 dark:bg-orange-950/20 p-4 space-y-3"
    data-testid="workflow-pending-approval"
  >
    <div class="flex items-start gap-3">
      <UIcon
        name="i-lucide-pause-circle"
        class="size-5 shrink-0 text-orange-600 dark:text-orange-400 mt-0.5"
      />
      <div class="min-w-0">
        <p class="text-sm font-semibold">
          Paused — waiting for your approval
        </p>
        <p class="text-xs text-muted">
          The workflow stopped at an approval step. Nothing runs until you decide.
          <template v-if="expiresAt">
            Without a decision by {{ expiresAt }}, the workflow stops.
          </template>
        </p>
      </div>
    </div>

    <USkeleton
      v-if="isLoading"
      class="h-28 w-full rounded-xl"
    />
    <ApprovalCard
      v-else-if="approval"
      :approval="approval"
      :loading="decideMutation.isPending.value"
      @approve="decide('approve')"
      @reject="decide('reject')"
    />
  </div>
</template>
