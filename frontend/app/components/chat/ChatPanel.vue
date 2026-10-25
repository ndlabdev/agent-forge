<script setup lang="ts">
defineProps<{
  agentId: string
  /** You manage the agent: you may read everyone's chats with it (backend core/run_access). */
  canManage?: boolean
}>()

// ?session=… opens that conversation (a run's page links to the chat it was a
// turn of — docs/RUNS_UI_PLAN.md R12); the open one stays in the URL.
const route = useRoute()
const router = useRouter()
const fromQuery = () => {
  const v = route.query.session
  return typeof v === 'string' && /^[\w-]{1,64}$/.test(v) ? v : null
}
const activeSessionId = ref<string | null>(fromQuery())
watch(() => route.query.session, () => {
  const v = fromQuery()
  if (v !== activeSessionId.value) activeSessionId.value = v
})
watch(activeSessionId, (id) => {
  if (id === fromQuery()) return
  const { session: _, ...rest } = route.query
  router.replace({ query: id ? { ...rest, session: id } : rest, hash: route.hash })
})

function onSelect(sessionId: string) {
  activeSessionId.value = sessionId || null
}
</script>

<template>
  <div class="flex h-[calc(100vh-200px)] min-h-[480px] rounded-lg border border-default overflow-hidden bg-default">
    <!-- Phones: the list or the open conversation, one at a time; md+: side by side. -->
    <ChatSessionList
      :agent-id="agentId"
      :can-manage="canManage"
      :active-session-id="activeSessionId"
      :class="activeSessionId ? 'hidden md:flex' : 'max-md:w-full max-md:border-r-0'"
      @select="onSelect"
    />
    <div
      class="flex-1 flex-col min-w-0"
      :class="activeSessionId ? 'flex' : 'hidden md:flex'"
    >
      <div
        v-if="activeSessionId"
        class="md:hidden border-b border-default px-2 py-1.5"
      >
        <UButton
          size="xs"
          variant="ghost"
          color="neutral"
          icon="i-lucide-arrow-left"
          @click="activeSessionId = null"
        >
          Conversations
        </UButton>
      </div>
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
