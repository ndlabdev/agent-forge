<script setup lang="ts">
import type { ChatMessage } from '~/types/chat'
import type { RunEvent } from '~/types/run'

const props = defineProps<{
  messages: ChatMessage[]
  streamingText?: string
  streamingEvents?: RunEvent[]
  isStreaming?: boolean
}>()

const scrollContainer = ref<HTMLElement>()

function scrollToBottom(smooth = true) {
  nextTick(() => {
    const el = scrollContainer.value
    if (!el) return
    el.scrollTo({ top: el.scrollHeight, behavior: smooth ? 'smooth' : 'auto' })
  })
}

watch(() => props.messages.length, () => scrollToBottom())
watch(() => props.streamingText, () => scrollToBottom(false))
watch(() => props.streamingEvents?.length, () => scrollToBottom(false))
watch(() => props.isStreaming, (val) => {
  if (val) scrollToBottom(false)
})

onMounted(() => scrollToBottom(false))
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
    />
  </div>
</template>
