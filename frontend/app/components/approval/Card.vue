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
            {{ stepMessage ? stepMessage.name : toolName }}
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
      v-if="stepMessage"
      class="text-sm whitespace-pre-wrap break-words max-h-48 overflow-y-auto"
    >
      {{ stepMessage.message }}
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

    <p
      v-if="approval.is_yours === false"
      class="text-xs text-muted"
    >
      In {{ approval.requested_by || 'a member' }}'s run
    </p>

    <!-- Someone who only uses the agent: its managers decide -->
    <p
      v-if="approval.status === 'pending' && approval.can_decide === false"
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
      v-else-if="approval.status === 'pending'"
      class="flex items-center gap-2"
    >
      <template v-if="!rejecting">
        <UButton
          label="Approve"
          icon="i-lucide-check"
          size="sm"
          color="success"
          :loading="loading"
          @click="emit('approve')"
        />
        <UButton
          label="Reject"
          icon="i-lucide-x"
          size="sm"
          color="error"
          variant="outline"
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
