<script setup lang="ts">
import type { ApprovalRequest } from '~/types/approval'
import { formatShortDate } from '~/utils/formatters'
import { APPROVAL_STATUS_COLORS } from '~/utils/constants'

const props = defineProps<{
  approval: ApprovalRequest
  loading: boolean
}>()

// A tool that asks for approval of one particular call (the browser) says why.
const why = computed(() => {
  const w = (props.approval.tool_input as Record<string, unknown> | null)?.why
  return typeof w === 'string' ? w : null
})

// An approval step (of a multi-step agent's run, or a workflow run): what to
// approve is a message, not a tool call.
const workflowMessage = computed(() => {
  const input = props.approval.tool_input as Record<string, unknown> | null
  if (props.approval.tool_name === 'pipeline_approval') {
    return { name: String(input?.agent_name ?? 'Approval'), message: String(input?.message ?? '') }
  }
  if (!props.approval.workflow_run_id) return null
  return { name: String(input?.workflow_name ?? 'Workflow'), message: String(input?.message ?? '') }
})

defineEmits<{
  approve: []
  reject: []
}>()
</script>

<template>
  <div class="rounded-xl border border-default bg-default p-4 space-y-3">
    <div class="flex items-center justify-between gap-3">
      <div class="flex items-center gap-3">
        <div class="flex items-center justify-center size-9 rounded-xl bg-orange-100 dark:bg-orange-900/30">
          <UIcon
            name="i-lucide-shield-alert"
            class="size-4.5 text-orange-600 dark:text-orange-400"
          />
        </div>
        <div>
          <p class="text-sm font-semibold">
            {{ workflowMessage ? workflowMessage.name : approval.tool_name }}
          </p>
          <p class="text-xs text-muted">
            Step {{ approval.step }} &middot; {{ formatShortDate(approval.created_at) }}
          </p>
        </div>
      </div>

      <UBadge
        :color="APPROVAL_STATUS_COLORS[approval.status]"
        variant="subtle"
        size="xs"
      >
        {{ approval.status }}
      </UBadge>
    </div>

    <UAlert
      v-if="why"
      color="warning"
      variant="subtle"
      icon="i-lucide-mouse-pointer-click"
      :title="why"
      description="This may not be undoable. Approve only if you want the agent to do it."
    />

    <p
      v-if="workflowMessage"
      class="text-sm whitespace-pre-wrap break-words max-h-48 overflow-y-auto"
    >
      {{ workflowMessage.message }}
    </p>

    <!-- Tool input preview -->
    <div
      v-else
      class="bg-muted/30 rounded-lg p-3"
    >
      <p class="text-[10px] font-semibold text-muted uppercase tracking-wider mb-1">
        Tool Input
      </p>
      <pre class="text-xs font-mono whitespace-pre-wrap break-all max-h-32 overflow-y-auto">{{ JSON.stringify(approval.tool_input, null, 2) }}</pre>
    </div>

    <!-- Actions (only for pending) -->
    <div
      v-if="approval.status === 'pending'"
      class="flex items-center gap-2"
    >
      <UButton
        label="Approve"
        icon="i-lucide-check"
        size="sm"
        color="success"
        :loading="loading"
        @click="$emit('approve')"
      />
      <UButton
        label="Reject"
        icon="i-lucide-x"
        size="sm"
        color="error"
        variant="outline"
        :loading="loading"
        @click="$emit('reject')"
      />
    </div>

    <!-- Decision info -->
    <p
      v-else-if="approval.decided_at"
      class="text-xs text-muted"
    >
      {{ approval.status === 'approved' ? 'Approved' : 'Rejected' }} {{ formatShortDate(approval.decided_at) }}
    </p>
  </div>
</template>
