<script setup lang="ts">
import type { ApprovalRequest } from '~/types/approval'
import { formatShortDate } from '~/utils/formatters'
import { APPROVAL_STATUS_PILL, APPROVE_BUTTON_CLASS, REJECT_BUTTON_CLASS } from '~/utils/constants'
import { summarizeApproval } from '~/utils/approvalSummary'

const props = defineProps<{
  approval: ApprovalRequest
  loading: boolean
}>()

// An approval step of a multi-step agent's run: what to approve is a
// message, not a tool call.
const stepMessage = computed(() => {
  if (props.approval.tool_name !== 'pipeline_approval') return null
  const input = props.approval.tool_input as Record<string, unknown> | null
  return { name: String(input?.agent_name ?? 'Approval'), message: String(input?.message ?? '') }
})

// An MCP tool's call name (mcp_<handle>_<tool>) reads as "tool · Server (MCP)".
const { toolLabels } = useToolMaps()
const toolName = computed(() => toolLabels.value[props.approval.tool_name] ?? props.approval.tool_name)
// What the call will do, in a sentence and fields — not its JSON (docs/APPROVAL_CARD_PLAN.md).
const summary = computed(() => summarizeApproval(props.approval.tool_name, props.approval.tool_input, toolName.value))
// Past its time it waits for nobody, even before the sweep marks it expired.
const now = useNow({ interval: 30_000 })
const overdue = computed(() =>
  new Date(props.approval.created_at).getTime() + props.approval.timeout_seconds * 1000 <= now.value.getTime())
const status = computed(() => props.approval.status === 'pending' && overdue.value ? 'expired' : props.approval.status)
const pill = computed(() => APPROVAL_STATUS_PILL[status.value])

const emit = defineEmits<{
  approve: []
  /** note: for an approval step, what the reviewer wants changed (optional). */
  reject: [note?: string]
}>()

// Rejecting an approval step: a word on what should change goes to the step that is redone.
const rejecting = ref(false)
const note = ref('')

function onReject() {
  if (stepMessage.value && !rejecting.value) {
    rejecting.value = true
    return
  }
  emit('reject', note.value)
}
</script>

<template>
  <div
    class="rounded-xl border border-default bg-default p-4 space-y-3"
    data-testid="approval-card"
  >
    <div class="flex items-start gap-3">
      <div class="flex items-center justify-center size-9 shrink-0 rounded-xl bg-orange-100 dark:bg-orange-900/30">
        <UIcon
          name="i-lucide-shield-alert"
          class="size-4.5 text-orange-600 dark:text-orange-400"
        />
      </div>
      <div class="min-w-0 flex-1">
        <p class="text-sm font-semibold [overflow-wrap:anywhere]">
          {{ stepMessage ? stepMessage.name : summary.sentence }}
        </p>
        <p class="text-xs text-muted">
          <template v-if="!stepMessage">
            {{ toolName }} &middot;
          </template>
          <template v-if="approval.agent_name && !stepMessage">
            {{ approval.agent_name }} &middot;
          </template>
          Step {{ approval.step }} &middot; {{ formatShortDate(approval.created_at) }}
        </p>
      </div>
      <span
        class="shrink-0 rounded-md px-2 py-0.5 text-xs font-medium"
        :class="pill.class"
      >{{ pill.label }}</span>
    </div>

    <p
      v-if="stepMessage"
      class="text-sm whitespace-pre-wrap break-words max-h-48 overflow-y-auto"
    >
      {{ stepMessage.message }}
    </p>

    <ApprovalSummary
      v-else
      :summary="summary"
      :input="approval.tool_input"
      :asking="status === 'pending'"
    />

    <p
      v-if="approval.is_yours === false"
      class="text-xs text-muted"
    >
      In {{ approval.requested_by || 'a member' }}'s run
    </p>

    <!-- Someone who only uses the agent: its managers decide -->
    <p
      v-if="status === 'pending' && approval.can_decide === false"
      class="flex items-center gap-1.5 text-xs text-muted"
      data-testid="approval-waiting-managers"
    >
      <UIcon
        name="i-lucide-hourglass"
        class="size-3.5"
      />
      Waiting for the agent's managers to decide — the run goes on once they do.
    </p>

    <!-- Actions (only for pending) -->
    <div
      v-else-if="status === 'pending'"
      class="flex items-center gap-2"
    >
      <template v-if="!rejecting">
        <UButton
          label="Approve"
          icon="i-lucide-check"
          size="sm"
          :class="APPROVE_BUTTON_CLASS"
          :loading="loading"
          @click="emit('approve')"
        />
        <UButton
          label="Reject"
          icon="i-lucide-x"
          size="sm"
          color="error"
          variant="outline"
          :class="REJECT_BUTTON_CLASS"
          :loading="loading"
          @click="onReject"
        />
      </template>
      <div
        v-else
        class="w-full space-y-2"
        data-testid="reject-note"
      >
        <UTextarea
          v-model="note"
          :rows="2"
          maxlength="1000"
          autofocus
          placeholder="What should change? (optional)"
          aria-label="What should change?"
          class="w-full text-sm"
        />
        <div class="flex items-center gap-2">
          <UButton
            label="Reject"
            icon="i-lucide-x"
            size="sm"
            color="error"
            :loading="loading"
            @click="onReject"
          />
          <UButton
            label="Back"
            size="sm"
            color="neutral"
            variant="ghost"
            :disabled="loading"
            @click="rejecting = false"
          />
        </div>
      </div>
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
