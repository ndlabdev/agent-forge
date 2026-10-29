<script setup lang="ts">
import { useApprovalQuery, useDecideApprovalMutation } from '~/queries/useApprovals'
import { getErrorCode, getErrorMessage } from '~/utils/error'
import { formatDateTime } from '~/utils/formatters'
import { APPROVAL_STATUS_PILL, APPROVE_BUTTON_CLASS, REJECT_BUTTON_CLASS } from '~/utils/constants'
import { summarizeApproval } from '~/utils/approvalSummary'

// Opened from an approval push notification — designed to be decided on a
// phone in a few seconds: context up top, two large buttons pinned below.
definePageMeta({ middleware: 'auth' })

const route = useRoute()
const approvalId = computed(() => route.params.id as string)
const toast = useToast()

const { data, isLoading, isError, refetch } = useApprovalQuery(approvalId)
const approval = computed(() => data.value?.data ?? null)
const decideMutation = useDecideApprovalMutation()
const pendingAction = ref<'approve' | 'reject' | null>(null)
// Rejecting an approval step: what should change, for the step that is redone.
const note = ref('')

// Past its time it waits for nobody, even before the sweep marks it expired.
const now = useNow({ interval: 30_000 })
const overdue = computed(() => !!approval.value && new Date(approval.value.expires_at).getTime() <= now.value.getTime())
const shownStatus = computed(() => approval.value?.status === 'pending' && overdue.value ? 'expired' : approval.value?.status ?? 'pending')
const isPending = computed(() => shownStatus.value === 'pending')
const pill = computed(() => APPROVAL_STATUS_PILL[shownStatus.value])

const { toolLabels } = useToolMaps()
const toolName = computed(() => approval.value ? toolLabels.value[approval.value.tool_name] ?? approval.value.tool_name : '')
const summary = computed(() => approval.value ? summarizeApproval(approval.value.tool_name, approval.value.tool_input, toolName.value) : null)
// Someone who only uses the agent sees it waits; its managers decide.
const canDecide = computed(() => approval.value?.can_decide !== false)
// An approval step of a multi-step agent's run — not a tool call of an agent run.
const stepApproval = computed(() => {
  const a = approval.value
  if (a?.tool_name !== 'pipeline_approval') return null
  return { name: a.agent_name || String(a.tool_input?.agent_name ?? 'Agent'), message: String(a.tool_input?.message ?? '') }
})
const statusMessage = computed(() => {
  if (!approval.value) return ''
  if (!stepApproval.value) return STATUS_MESSAGE[shownStatus.value]
  if (shownStatus.value === 'approved') return 'Approved — the run continued.'
  return shownStatus.value === 'expired'
    ? 'Expired — nobody decided in time, so the run stopped.'
    : 'Rejected — the run took its rejection path.'
})
const showTask = ref(false)

const STATUS_MESSAGE: Record<string, string> = {
  approved: 'Approved — the run continues with this tool.',
  rejected: 'Rejected — the run continues without this tool.',
  expired: 'Expired — nobody decided in time, so the tool was not used.'
}

async function decide(action: 'approve' | 'reject') {
  if (!approval.value) return
  pendingAction.value = action
  try {
    await decideMutation.mutateAsync({ id: approval.value.id, action, comment: stepApproval.value ? note.value : undefined })
    toast.add({ title: action === 'approve' ? 'Approved' : 'Rejected', color: 'success' })
  } catch (err: unknown) {
    const code = getErrorCode(err)
    const settled = code === 'ALREADY_DECIDED' || code === 'APPROVAL_EXPIRED'
    toast.add({
      title: code === 'APPROVAL_EXPIRED' ? 'Expired' : code === 'ALREADY_DECIDED' ? 'Already decided' : 'Error',
      description: getErrorMessage(err),
      color: settled ? 'warning' : 'error'
    })
  } finally {
    pendingAction.value = null
    await refetch()
  }
}
</script>

<template>
  <UDashboardPanel id="approval-review">
    <template #header>
      <AppNavbar title="Review approval">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            to="/approvals"
            color="neutral"
            variant="ghost"
            icon="i-lucide-list"
            aria-label="All approvals"
          />
        </template>
      </AppNavbar>
    </template>

    <template #body>
      <div class="max-w-xl mx-auto w-full space-y-4 pb-28">
        <div
          v-if="isLoading"
          class="space-y-3"
        >
          <USkeleton class="h-24 rounded-xl" />
          <USkeleton class="h-40 rounded-xl" />
        </div>

        <div
          v-else-if="isError || !approval"
          class="rounded-xl border border-dashed border-default p-8 text-center space-y-3"
        >
          <UIcon
            name="i-lucide-search-x"
            class="size-6 text-muted mx-auto"
          />
          <p class="text-sm font-medium">
            Approval not found
          </p>
          <UButton
            to="/approvals"
            color="neutral"
            variant="outline"
            label="Go to approvals"
          />
        </div>

        <template v-else>
          <!-- Who wants to do what -->
          <div class="rounded-xl border border-default p-4 space-y-3">
            <div class="flex items-start justify-between gap-3">
              <div class="min-w-0">
                <p class="text-xs text-muted">
                  {{ stepApproval ? 'Waiting for your approval' : `${approval.agent_name || 'The agent'} · ${toolName}` }}
                </p>
                <p class="text-lg font-semibold [overflow-wrap:anywhere]">
                  {{ stepApproval ? stepApproval.name : summary?.sentence }}
                </p>
              </div>
              <span
                class="shrink-0 rounded-md px-2 py-0.5 text-xs font-medium"
                :class="pill.class"
              >{{ pill.label }}</span>
            </div>

            <p
              v-if="isPending"
              class="text-xs text-muted"
            >
              <template v-if="stepApproval">
                The run is paused until you decide. Without a decision by
                {{ formatDateTime(approval.expires_at) }}, the run stops.
              </template>
              <template v-else>
                The run is paused until you decide. Without a decision by
                {{ formatDateTime(approval.expires_at) }}, the tool is skipped and the run continues.
              </template>
            </p>
            <p
              v-else
              class="text-sm"
            >
              {{ statusMessage }}
            </p>
          </div>

          <!-- What to approve (an approval step) -->
          <div
            v-if="stepApproval"
            class="rounded-xl border border-default p-4"
          >
            <p class="text-sm whitespace-pre-wrap break-words">
              {{ stepApproval.message }}
            </p>
          </div>

          <!-- What the tool call will do -->
          <div
            v-else-if="summary"
            class="rounded-xl border border-default p-4"
          >
            <ApprovalSummary
              :summary="summary"
              :input="approval.tool_input"
              :asking="isPending"
            />
          </div>

          <!-- Run context -->
          <div
            v-if="approval.run_task"
            class="rounded-xl border border-default p-4 space-y-2"
          >
            <button
              type="button"
              class="flex w-full items-center justify-between text-left"
              @click="showTask = !showTask"
            >
              <span class="text-[10px] font-semibold text-muted uppercase tracking-wider">Task</span>
              <UIcon
                :name="showTask ? 'i-lucide-chevron-up' : 'i-lucide-chevron-down'"
                class="size-4 text-muted"
              />
            </button>
            <p
              class="text-sm whitespace-pre-wrap break-words"
              :class="{ 'line-clamp-3': !showTask }"
            >
              {{ approval.run_task }}
            </p>
          </div>

          <p
            v-if="approval.is_yours === false"
            class="text-xs text-muted"
            data-testid="approval-requested-by"
          >
            In {{ approval.requested_by || 'a member' }}'s run — you decide as one who manages the agent; the run itself stays theirs.
          </p>
          <!-- Their run opens for those who manage its agent (backend core/run_access) -->
          <UButton
            v-if="approval.is_yours !== false || canDecide"
            :to="`/runs/${approval.run_id}`"
            color="neutral"
            variant="ghost"
            icon="i-lucide-external-link"
            label="Open run"
            block
          />
        </template>
      </div>

      <UAlert
        v-if="approval && isPending && !canDecide"
        icon="i-lucide-hourglass"
        color="neutral"
        variant="subtle"
        title="Waiting for the agent's managers"
        description="You can use this agent; those who manage it decide its approvals. The run goes on once they do."
        class="lg:max-w-xl lg:mx-auto"
        data-testid="approval-waiting-managers"
      />

      <!-- Large, thumb-reachable actions pinned to the bottom on small screens -->
      <div
        v-if="approval && isPending && canDecide"
        class="fixed inset-x-0 bottom-0 z-10 border-t border-default bg-default/95 backdrop-blur p-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] lg:static lg:border-0 lg:bg-transparent lg:p-0 lg:max-w-xl lg:mx-auto"
      >
        <div
          v-if="stepApproval"
          class="max-w-xl mx-auto mb-3"
        >
          <UTextarea
            v-model="note"
            :rows="2"
            maxlength="1000"
            placeholder="If you reject: what should change? (optional)"
            aria-label="What should change?"
            class="w-full text-sm"
          />
        </div>
        <div class="grid grid-cols-2 gap-3 max-w-xl mx-auto">
          <UButton
            label="Reject"
            color="error"
            variant="outline"
            size="xl"
            icon="i-lucide-x"
            :class="REJECT_BUTTON_CLASS"
            block
            :loading="pendingAction === 'reject'"
            :disabled="pendingAction !== null"
            @click="decide('reject')"
          />
          <UButton
            label="Approve"
            size="xl"
            icon="i-lucide-check"
            :class="APPROVE_BUTTON_CLASS"
            block
            :loading="pendingAction === 'approve'"
            :disabled="pendingAction !== null"
            @click="decide('approve')"
          />
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
