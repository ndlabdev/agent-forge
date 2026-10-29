<script setup lang="ts">
import { useDecideApprovalMutation, useRunPendingApprovalsQuery } from '~/queries/useApprovals'
import { getErrorCode, getErrorMessage } from '~/utils/error'

const props = defineProps<{ runId: string }>()
const emit = defineEmits<{ decided: [] }>()

const toast = useToast()
const { data, isLoading } = useRunPendingApprovalsQuery(() => props.runId)
const approval = computed(() => data.value?.data?.[0] ?? null)
// A step of a multi-step agent waiting for approval (not a tool call).
const isStep = computed(() => approval.value?.tool_name === 'pipeline_approval')
const decideMutation = useDecideApprovalMutation()

const expiresAt = computed(() => {
  if (!approval.value) return null
  const created = new Date(approval.value.created_at).getTime()
  return new Date(created + approval.value.timeout_seconds * 1000).toLocaleString()
})

// No pending approval left (decided here or elsewhere, or expired) → the run
// is resuming; let the page switch to the live stream.
watch([isLoading, approval], ([loading, current]) => {
  if (!loading && !current) emit('decided')
})

async function decide(action: 'approve' | 'reject', comment?: string) {
  if (!approval.value) return
  try {
    await decideMutation.mutateAsync({ id: approval.value.id, action, comment })
    toast.add({
      title: isStep.value
        ? (action === 'approve' ? 'Approved — the run continues' : 'Rejected')
        : (action === 'approve' ? 'Tool approved — resuming run' : 'Tool rejected — resuming run'),
      color: 'success'
    })
    emit('decided')
  } catch (err: unknown) {
    const msg = getErrorMessage(err)
    const code = getErrorCode(err)
    if (code === 'ALREADY_DECIDED' || code === 'APPROVAL_EXPIRED') {
      toast.add({
        title: code === 'APPROVAL_EXPIRED' ? 'Expired' : 'Already decided',
        description: code === 'APPROVAL_EXPIRED' ? msg : 'This request was decided elsewhere or has expired.',
        color: 'warning'
      })
      emit('decided')
    } else {
      toast.add({ title: 'Error', description: msg, color: 'error' })
    }
  }
}
</script>

<template>
  <div class="rounded-xl border border-orange-300/60 dark:border-orange-800/60 bg-orange-50/50 dark:bg-orange-950/20 p-4 space-y-3">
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
          <template v-if="isStep">
            The run stopped at an approval step. Nothing runs until you decide.
            <template v-if="expiresAt">
              Without a decision by {{ expiresAt }}, the run stops.
            </template>
          </template>
          <template v-else>
            The agent stopped before running a tool that needs approval. Nothing runs until you decide.
            <template v-if="expiresAt">
              If there's no decision by {{ expiresAt }}, the tool is skipped and the run continues.
            </template>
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
      @reject="decide('reject', $event)"
    />
  </div>
</template>
