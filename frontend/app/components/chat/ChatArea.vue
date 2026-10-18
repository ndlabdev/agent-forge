<script setup lang="ts">
import { useChatSessionQuery, useSendMessageMutation } from '~/queries/useChat'
import { useRunPendingApprovalsQuery } from '~/queries/useApprovals'
import { useChatWebSocket } from '~/composables/useWebSocket'
import type { ChatMessage } from '~/types/chat'
import type { ResearchDepth, RunEvent } from '~/types/run'

const props = defineProps<{
  sessionId: string
}>()

const toast = useToast()

const { data: sessionData, isLoading, refetch } = useChatSessionQuery(() => props.sessionId)
const sendMutation = useSendMessageMutation(() => props.sessionId)
// The agent of this conversation (cached by its page): one with steps takes text only.
const sessionAgentId = computed(() => sessionData.value?.data?.agent_id ?? '')
const { data: sessionAgent } = useAgentQuery(sessionAgentId, () => !!sessionAgentId.value)
const isMultiStep = computed(() => !!sessionAgent.value?.data?.pipeline?.length)

const session = computed(() => sessionData.value?.data)
const messages = computed<ChatMessage[]>(() => session.value?.messages ?? [])

const activeRunId = ref<string | null>(null)
const streamingText = ref('')
const streamingEvents = ref<RunEvent[]>([])
const isStreaming = ref(false)
// True when the stream was attached to a turn already in flight (page load /
// session switch): its earlier events — including an approval request — were
// missed, so the pending approval has to be fetched.
const attachedMidTurn = ref(false)
let activeWs: ReturnType<typeof useChatWebSocket> | null = null
let textWatchStop: (() => void) | null = null
let eventsWatchStop: (() => void) | null = null
let doneWatchStop: (() => void) | null = null

function teardownWs() {
  textWatchStop?.()
  eventsWatchStop?.()
  doneWatchStop?.()
  textWatchStop = null
  eventsWatchStop = null
  doneWatchStop = null
  if (!activeWs) return
  activeWs.close()
  activeWs = null
}

watch(() => props.sessionId, () => {
  teardownWs()
  activeRunId.value = null
  streamingText.value = ''
  streamingEvents.value = []
  isStreaming.value = false
})

// Auto-attach WS for any assistant placeholder still being filled in
watch(messages, (msgs) => {
  if (!msgs.length) return
  const last = msgs[msgs.length - 1]
  if (!last) return
  if (last.role === 'assistant' && !last.content && !last.error && last.run_id && activeRunId.value !== last.run_id) {
    attachWs(last.run_id)
    attachedMidTurn.value = true
  }
}, { immediate: true })

function attachWs(runId: string) {
  teardownWs()
  attachedMidTurn.value = false
  activeRunId.value = runId
  streamingText.value = ''
  streamingEvents.value = []
  isStreaming.value = true

  const ws = useChatWebSocket(props.sessionId, runId)
  activeWs = ws

  textWatchStop = watch(ws.streamingText, (val) => {
    streamingText.value = val
  })
  // Watch length, not the array — pushing to the events ref already triggers
  // reactivity; deep:true would walk the whole array on every push (O(n²)
  // over a long run). length is O(1) and triggers on every push().
  eventsWatchStop = watch(() => ws.events.value.length, () => {
    streamingEvents.value = ws.events.value.slice()
  })
  doneWatchStop = watch(ws.isDone, async (done) => {
    if (!done) return
    // Keep the streaming bubble visible until refetch returns the persisted
    // assistant content; otherwise there's a flicker between bubble-disappear
    // and refetched-message-appear. The backend now emits `done` after commit,
    // so refetch is guaranteed to see the saved content.
    try {
      await refetch()
    } finally {
      isStreaming.value = false
      streamingText.value = ''
      streamingEvents.value = []
    }
  })
}

// Approval for the in-flight turn. Only polled once the turn signals it needs
// one (or when its earlier events were missed), not on every chat turn.
const approvalSignalled = computed(() => streamingEvents.value.some(
  ev => ev.event === 'approval_needed'
    || (ev.event === 'status_change' && ev.data.status === 'waiting_approval')
))
const { data: turnApprovals } = useRunPendingApprovalsQuery(
  () => activeRunId.value ?? '',
  () => isStreaming.value && (approvalSignalled.value || attachedMidTurn.value)
)
const turnApproval = computed(() =>
  isStreaming.value ? (turnApprovals.value?.data?.[0] ?? null) : null
)

async function onSend(payload: { content: string, files: File[], research?: { depth: ResearchDepth, include_kb: boolean } }) {
  if (isStreaming.value) {
    toast.add({ title: 'Please wait', description: 'Assistant is still responding.', color: 'warning' })
    return
  }
  // Optimistic streaming UI — show "Thinking…" immediately, before the WS
  // even attaches. This removes the visual gap between send and first event.
  isStreaming.value = true
  streamingText.value = ''
  streamingEvents.value = []
  try {
    const res = await sendMutation.mutateAsync({
      content: payload.content,
      files: payload.files.length > 0 ? payload.files : undefined,
      research: payload.research
    })
    attachWs(res.data.run_id)
  } catch (err) {
    isStreaming.value = false
    const code = getErrorCode(err)
    const msg = getErrorMessage(err, 'Failed to send message.')
    const title = code === 'IMAGE_LIMIT_EXCEEDED' || code === 'IMAGE_SIZE_EXCEEDED'
      ? 'Image limit'
      : code === 'RESEARCH_DEPTH_NOT_ALLOWED' ? 'Upgrade needed' : 'Error'
    toast.add({ title, description: msg, color: 'error' })
  }
}

onBeforeUnmount(() => teardownWs())
</script>

<template>
  <div class="flex flex-col h-full flex-1 min-w-0">
    <div class="px-4 py-3 border-b border-default flex items-center justify-between">
      <div class="flex-1 min-w-0">
        <h3 class="text-sm font-semibold truncate">
          {{ session?.title ?? 'Loading…' }}
        </h3>
        <p
          v-if="session"
          class="text-[11px] text-muted tabular-nums"
        >
          {{ session.message_count }} messages · {{ session.total_tokens }} tokens
        </p>
      </div>
    </div>

    <div
      v-if="isLoading"
      class="flex-1 flex items-center justify-center text-muted"
    >
      <UIcon
        name="i-lucide-loader-2"
        class="size-5 animate-spin"
      />
    </div>
    <ChatMessageList
      v-else
      :messages="messages.filter(m => m.role !== 'assistant' || m.content || m.error)"
      :streaming-text="streamingText"
      :streaming-events="streamingEvents"
      :streaming-run-id="activeRunId"
      :is-streaming="isStreaming"
    />

    <ChatApprovalPrompt
      v-if="turnApproval"
      :key="turnApproval.id"
      :approval="turnApproval"
    />

    <UAlert
      v-if="session?.chat_by"
      color="neutral"
      variant="subtle"
      icon="i-lucide-eye"
      :title="`${session.chat_by}'s conversation`"
      description="You read it because you manage this agent. Writing in it is theirs to do."
      class="m-3 w-auto"
      data-testid="chat-by-someone-else"
    />
    <ChatInputBar
      v-else
      :text-only="isMultiStep"
      :tier="sessionAgent?.data?.plan"
      :disabled="isStreaming || sendMutation.isPending.value"
      @send="onSend"
    />
  </div>
</template>
