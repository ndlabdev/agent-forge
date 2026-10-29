<script setup lang="ts">
import type { ApprovalRequest } from '~/types/approval'
import { useDecideApprovalMutation } from '~/queries/useApprovals'
import { getErrorCode, getErrorMessage } from '~/utils/error'

// Inline decision for a chat turn paused on a tool approval. After a decision
// the run resumes and its events continue on the turn's existing stream.
const props = defineProps<{ approval: ApprovalRequest }>()

const toast = useToast()
const decideMutation = useDecideApprovalMutation()

async function decide(action: 'approve' | 'reject', comment?: string) {
  try {
    await decideMutation.mutateAsync({ id: props.approval.id, action, comment })
  } catch (err: unknown) {
    const code = getErrorCode(err)
    toast.add({
      title: code === 'APPROVAL_EXPIRED' ? 'Expired' : code === 'ALREADY_DECIDED' ? 'Already decided' : 'Error',
      description: getErrorMessage(err),
      color: code === 'APPROVAL_EXPIRED' || code === 'ALREADY_DECIDED' ? 'warning' : 'error'
    })
  }
}
</script>

<template>
  <div class="px-4 pb-2">
    <p class="text-xs text-muted mb-2 flex items-center gap-1.5">
      <UIcon
        name="i-lucide-pause-circle"
        class="size-3.5 text-orange-500"
      />
      The assistant is paused until you decide.
    </p>
    <ApprovalCard
      :approval="approval"
      :loading="decideMutation.isPending.value"
      @approve="decide('approve')"
      @reject="decide('reject', $event)"
    />
  </div>
</template>
