<script setup lang="ts">
import type { ChatMessage } from '~/types/chat'
import type { RunEvent } from '~/types/run'

const props = defineProps<{
  messages: ChatMessage[]
  streamingText?: string
  streamingEvents?: RunEvent[]
  streamingRunId?: string | null
  isStreaming?: boolean
}>()

const scrollContainer = ref<HTMLElement>()

// Coalesce all scroll triggers into one rAF so 4 watchers firing in the same
// tick (new token → text + events both change) only schedule ONE scroll —
// previously they queued competing scroll animations against each other.
let scrollPending = false
function scheduleScroll(smooth = false) {
  if (scrollPending) return
  scrollPending = true
  requestAnimationFrame(() => {
    scrollPending = false
    const el = scrollContainer.value
    if (!el) return
    el.scrollTo({ top: el.scrollHeight, behavior: smooth ? 'smooth' : 'auto' })
  })
}

watch(() => props.messages.length, () => scheduleScroll(true))
watch(
  () => [props.streamingText, props.streamingEvents?.length, props.isStreaming] as const,
  () => scheduleScroll(false),
)

onMounted(() => scheduleScroll(false))
</script>

<template>
  <div
    ref="scrollContainer"
    class="flex-1 overflow-y-auto px-4 py-4 space-y-4"
  >
    <div
      v-if="messages.length === 0 && !isStreaming"
      class="text-center text-sm text-muted py-12"
    >
      Start the conversation by typing a message below.
    </div>
    <ChatMessageBubble
      v-for="msg in messages"
      :key="msg.id"
      :message="msg"
    />
    <ChatStreamingMessage
      v-if="isStreaming"
      :text="streamingText ?? ''"
      :events="streamingEvents ?? []"
      :run-id="streamingRunId"
    />
  </div>
</template>
