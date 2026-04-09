<script setup lang="ts">
import { useDecideApprovalMutation } from '~/queries/useApprovals'
import { getErrorMessage } from '~/utils/error'

const props = defineProps<{ runId: string }>()
const emit = defineEmits<{ done: [] }>()

const toast = useToast()
const { events, isDone, isConnected, streamingText } = useRunWebSocket(props.runId)
const containerRef = ref<HTMLElement | null>(null)
const decideMutation = useDecideApprovalMutation()
const decidingId = ref<string | null>(null)
const decidedIds = ref<Record<string, true>>({})

// Extract pending approval from events
const pendingApproval = computed(() => {
  for (let i = events.value.length - 1; i >= 0; i--) {
    const ev = events.value[i]!
    if (ev.event === 'approval_needed' && !decidedIds.value[ev.data.approval_id as string]) {
      return ev
    }
  }
  return null
})

async function handleDecide(approvalId: string, action: 'approve' | 'reject') {
  decidingId.value = approvalId
  try {
    await decideMutation.mutateAsync({ id: approvalId, action })
    decidedIds.value = { ...decidedIds.value, [approvalId]: true }
    toast.add({ title: action === 'approve' ? 'Tool approved' : 'Tool rejected', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err), color: 'error' })
  } finally {
    decidingId.value = null
  }
}

watch(isDone, (val) => {
  if (val) emit('done')
})

watch([() => events.value.length, streamingText], async () => {
  await nextTick()
  containerRef.value?.scrollTo({ top: containerRef.value.scrollHeight, behavior: 'auto' })
})
</script>

<template>
  <div class="space-y-3">
    <div class="flex items-center gap-2 text-sm">
      <span
        v-if="!isDone"
        class="flex items-center gap-1.5 text-blue-500"
      >
        <UIcon
          name="i-lucide-radio"
          class="w-4 h-4 animate-pulse"
        />
        {{ isConnected ? 'Live' : 'Connecting…' }}
      </span>
      <span
        v-else
        class="flex items-center gap-1.5 text-muted"
      >
        <UIcon
          name="i-lucide-check"
          class="w-4 h-4"
        />
        Completed
      </span>
    </div>

    <div
      ref="containerRef"
      class="max-h-60 sm:max-h-80 overflow-y-auto rounded-lg border border-default bg-elevated p-3 sm:p-4"
    >
      <RunTimeline :events="events" />

      <!-- Streaming text output -->
      <div
        v-if="streamingText"
        class="mt-3 text-sm whitespace-pre-wrap text-muted"
      >
        {{ streamingText }}<span class="inline-block w-1.5 h-4 ml-0.5 bg-blue-500 rounded-sm animate-pulse align-text-bottom" />
      </div>

      <p
        v-if="events.length === 0 && !streamingText"
        class="text-sm text-muted italic"
      >
        Waiting for events…
      </p>
    </div>

    <!-- Inline approval card -->
    <div
      v-if="pendingApproval"
      class="rounded-lg border-2 border-orange-300 dark:border-orange-700 bg-orange-50 dark:bg-orange-950/20 p-4 animate-[fadeIn_0.3s_ease-out]"
    >
      <div class="flex items-start gap-3">
        <div class="flex items-center justify-center size-9 rounded-xl bg-orange-100 dark:bg-orange-900/30 shrink-0">
          <UIcon
            name="i-lucide-shield-alert"
            class="size-4.5 text-orange-600 dark:text-orange-400"
          />
        </div>
        <div class="flex-1 min-w-0">
          <p class="text-sm font-semibold">
            Approval needed: {{ pendingApproval.data.tool }}
          </p>
          <p class="text-xs text-muted mt-0.5">
            Agent wants to execute this tool. Review the input and approve or reject.
          </p>

          <!-- Tool input preview -->
          <div class="mt-2 bg-white dark:bg-gray-900 rounded-md border border-default p-2.5">
            <pre class="text-xs font-mono whitespace-pre-wrap break-all max-h-24 overflow-y-auto text-muted">{{ JSON.stringify(pendingApproval.data.input, null, 2) }}</pre>
          </div>

          <div class="flex items-center gap-2 mt-3">
            <UButton
              label="Approve"
              icon="i-lucide-check"
              size="sm"
              color="success"
              :loading="decidingId === (pendingApproval.data.approval_id as string)"
              @click="handleDecide(pendingApproval.data.approval_id as string, 'approve')"
            />
            <UButton
              label="Reject"
              icon="i-lucide-x"
              size="sm"
              color="error"
              variant="outline"
              :loading="decidingId === (pendingApproval.data.approval_id as string)"
              @click="handleDecide(pendingApproval.data.approval_id as string, 'reject')"
            />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
