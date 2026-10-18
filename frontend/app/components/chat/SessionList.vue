<script setup lang="ts">
import {
  useChatSessionsQuery,
  useCreateChatSessionMutation,
  useDeleteChatSessionMutation,
  useUpdateChatSessionMutation
} from '~/queries/useChat'
import type { ChatSession } from '~/types/chat'

const props = defineProps<{
  agentId: string
  activeSessionId: string | null
  canManage?: boolean
}>()

const emit = defineEmits<{
  select: [sessionId: string]
}>()

const toast = useToast()

// Everyone's chats on an agent you manage: to read; renaming and deleting stay theirs.
const everyone = ref(false)
const { data: sessionsData, isLoading } = useChatSessionsQuery(() => props.agentId, everyone)
const createMutation = useCreateChatSessionMutation(() => props.agentId)
const deleteMutation = useDeleteChatSessionMutation()
const renameMutation = useUpdateChatSessionMutation()

const sessions = computed<ChatSession[]>(
  () => sessionsData.value?.pages?.flatMap(p => p.data ?? []) ?? []
)

const search = ref('')
// Debounce the local filter so typing in the search box doesn't re-run the
// filter + re-render the list on every keystroke. 250ms is fast enough to
// feel instant while batching bursts of typing into a single update.
const searchDebounced = refDebounced(search, 250)
const filtered = computed(() => {
  const q = searchDebounced.value.trim().toLowerCase()
  if (!q) return sessions.value
  return sessions.value.filter(s => s.title.toLowerCase().includes(q))
})

// Reuse a still-empty session instead of spawning another one. The list is
// already sorted newest-first by the server, so the first match is the most
// recent empty slot the user opened.
const emptySession = computed<ChatSession | null>(
  () => sessions.value.find(s => s.message_count === 0) ?? null
)

async function onNew() {
  if (emptySession.value) {
    emit('select', emptySession.value.id)
    return
  }
  try {
    const res = await createMutation.mutateAsync({})
    emit('select', res.data.id)
  } catch (err) {
    toast.add({ title: 'Error', description: getErrorMessage(err), color: 'error' })
  }
}

const deleteTarget = ref<ChatSession | null>(null)
const renameTarget = ref<ChatSession | null>(null)
const renameValue = ref('')

async function confirmDelete() {
  if (!deleteTarget.value) return
  const id = deleteTarget.value.id
  deleteTarget.value = null
  try {
    await deleteMutation.mutateAsync(id)
    if (props.activeSessionId === id) emit('select', '')
  } catch (err) {
    toast.add({ title: 'Error', description: getErrorMessage(err), color: 'error' })
  }
}

async function confirmRename() {
  if (!renameTarget.value) return
  const title = renameValue.value.trim()
  if (!title) return
  try {
    await renameMutation.mutateAsync({ sessionId: renameTarget.value.id, title })
    renameTarget.value = null
  } catch (err) {
    toast.add({ title: 'Error', description: getErrorMessage(err), color: 'error' })
  }
}

function openRename(s: ChatSession) {
  renameTarget.value = s
  renameValue.value = s.title
}
</script>

<template>
  <div class="flex flex-col h-full border-r border-default w-72 shrink-0">
    <div class="p-3 border-b border-default space-y-2">
      <UButton
        block
        icon="i-lucide-plus"
        :loading="createMutation.isPending.value"
        @click="onNew"
      >
        New conversation
      </UButton>
      <UInput
        v-model="search"
        placeholder="Search…"
        icon="i-lucide-search"
        size="sm"
      />
      <label
        v-if="canManage"
        class="flex items-center gap-2 text-xs text-muted"
        data-testid="chats-everyone"
      >
        <USwitch
          v-model="everyone"
          size="xs"
        />
        Everyone's conversations
      </label>
    </div>

    <div class="flex-1 overflow-y-auto p-2 space-y-1">
      <div
        v-if="isLoading"
        class="text-center text-sm text-muted py-6"
      >
        Loading…
      </div>
      <div
        v-else-if="filtered.length === 0"
        class="text-center text-sm text-muted py-6"
      >
        {{ search ? 'No matches.' : 'No conversations yet.' }}
      </div>
      <ChatSessionItem
        v-for="s in filtered"
        :key="s.id"
        :session="s"
        :active="s.id === activeSessionId"
        :read-only="!!s.chat_by"
        @select="emit('select', s.id)"
        @delete="deleteTarget = s"
        @rename="openRename(s)"
      />
    </div>

    <UModal
      :open="!!renameTarget"
      title="Rename conversation"
      @update:open="(v: boolean) => { if (!v) renameTarget = null }"
    >
      <template #body>
        <UInput
          v-model="renameValue"
          placeholder="Conversation title"
          autofocus
          @keydown.enter="confirmRename"
        />
      </template>
      <template #footer>
        <UButton
          color="neutral"
          variant="outline"
          @click="renameTarget = null"
        >
          Cancel
        </UButton>
        <UButton
          :loading="renameMutation.isPending.value"
          @click="confirmRename"
        >
          Save
        </UButton>
      </template>
    </UModal>

    <CommonConfirmModal
      v-if="deleteTarget"
      :open="!!deleteTarget"
      title="Delete conversation?"
      :description="`This permanently deletes &ldquo;${deleteTarget.title}&rdquo; and all its messages.`"
      confirm-label="Delete"
      confirm-color="error"
      :loading="deleteMutation.isPending.value"
      @confirm="confirmDelete"
      @close="deleteTarget = null"
    />
  </div>
</template>
