<script setup lang="ts">
import { useChatSessionQuery, useSendMessageMutation } from '~/queries/useChat'
import { useChatWebSocket } from '~/composables/useWebSocket'
import type { ChatMessage } from '~/types/chat'

const props = defineProps<{
  sessionId: string
}>()

const toast = useToast()

const { data: sessionData, isLoading, refetch } = useChatSessionQuery(() => props.sessionId)
const sendMutation = useSendMessageMutation(() => props.sessionId)

const session = computed(() => sessionData.value?.data)
const messages = computed<ChatMessage[]>(() => session.value?.messages ?? [])

// Active streaming Run for current session (assistant placeholder being filled in)
const activeRunId = ref<string | null>(null)
const streamingText = ref('')
const isStreaming = ref(false)
let activeWs: ReturnType<typeof useChatWebSocket> | null = null

function teardownWs() {
  if (!activeWs) return
  activeWs.close()
  activeWs = null
}

watch(() => props.sessionId, () => {
  // Reset on session change
  teardownWs()
  activeRunId.value = null
  streamingText.value = ''
  isStreaming.value = false
})

// If the latest message is an empty assistant placeholder, attach WS
watch(messages, (msgs) => {
  if (!msgs.length) return
  const last = msgs[msgs.length - 1]
  if (last.role === 'assistant' && !last.content && !last.error && last.run_id && activeRunId.value !== last.run_id) {
    attachWs(last.run_id)
  }
}, { immediate: true })

function attachWs(runId: string) {
  teardownWs()
  activeRunId.value = runId
  streamingText.value = ''
  isStreaming.value = true

  const ws = useChatWebSocket(props.sessionId, runId)
  activeWs = ws

  watch(ws.streamingText, (val) => {
    streamingText.value = val
  })
  watch(ws.isDone, async (done) => {
    if (!done) return
    isStreaming.value = false
    streamingText.value = ''
    await refetch()
  })
}

async function onSend(payload: { content: string, files: File[] }) {
  if (isStreaming.value) {
    toast.add({ title: 'Please wait', description: 'Assistant is still responding.', color: 'warning' })
    return
  }
  try {
    const res = await sendMutation.mutateAsync({
      content: payload.content,
      files: payload.files.length > 0 ? payload.files : undefined
    })
    attachWs(res.data.run_id)
  } catch (err) {
    const code = getErrorCode(err)
    const msg = getErrorMessage(err, 'Failed to send message.')
    const title = code === 'IMAGE_LIMIT_EXCEEDED' || code === 'IMAGE_SIZE_EXCEEDED'
      ? 'Image limit'
      : 'Error'
    toast.add({ title, description: msg, color: 'error' })
  }
}

onBeforeUnmount(() => teardownWs())
</script>

<template>
  <div class="flex flex-col h-full flex-1">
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
      :is-streaming="isStreaming"
    />

    <ChatInputBar
      :disabled="isStreaming || sendMutation.isPending.value"
      @send="onSend"
    />
  </div>
</template>
