<script setup lang="ts">
defineProps<{
  agentId: string
}>()

const activeSessionId = ref<string | null>(null)

function onSelect(sessionId: string) {
  activeSessionId.value = sessionId || null
}
</script>

<template>
  <div class="flex h-[calc(100vh-200px)] min-h-[480px] rounded-lg border border-default overflow-hidden bg-default">
    <ChatSessionList
      :agent-id="agentId"
      :active-session-id="activeSessionId"
      @select="onSelect"
    />
    <div class="flex-1 flex flex-col min-w-0">
      <ChatArea
        v-if="activeSessionId"
        :key="activeSessionId"
        :session-id="activeSessionId"
      />
      <div
        v-else
        class="flex-1 flex flex-col items-center justify-center gap-3 text-center text-muted px-6"
      >
        <UIcon
          name="i-lucide-message-square-text"
          class="size-10"
        />
        <p class="text-sm">
          Select a conversation from the left, or start a new one.
        </p>
      </div>
    </div>
  </div>
</template>
