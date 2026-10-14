<script setup lang="ts">
import type { AgentMemory, MemoryKind } from '~/types/memory'
import { NOTE_CHARS, NOTES_PER_AGENT, PINNED_PER_AGENT } from '~/types/memory'
import { useMemoriesQuery, useMemoryMutation } from '~/queries/useMemories'
import { useAgentQuery, useUpdateAgentMutation } from '~/queries/useAgents'

// An agent's memory: notes its owner writes, used on every run once turned
// on. Runs saved before 2026-10-13 are listed apart — never used, kept a
// while so one can be turned into a note.
const props = defineProps<{ agentId: string }>()

const toast = useToast()
const { data: agentData } = useAgentQuery(() => props.agentId)
const agent = computed(() => agentData.value?.data)
const updateAgent = useUpdateAgentMutation(() => props.agentId)
const change = useMemoryMutation(() => props.agentId)

const search = ref('')
const debounced = refDebounced(search, 300)
const notesQuery = useMemoriesQuery(() => props.agentId, 'note', debounced)
const notes = computed(() => notesQuery.data.value?.pages.flatMap(p => p.data) ?? [])
const counts = computed(() => notesQuery.data.value?.pages[0]?.meta.counts ?? { note: 0, legacy: 0 })
const pinnedCount = computed(() => notes.value.filter(n => n.pinned).length)

const showLegacy = ref(false)
const legacyQuery = useMemoriesQuery(() => props.agentId, 'legacy')
const legacy = computed(() => legacyQuery.data.value?.pages.flatMap(p => p.data) ?? [])
const legacyGoneOn = computed(() => legacy.value[0]?.expires_at ? new Date(legacy.value[0].expires_at).toLocaleDateString() : '')

function failed(err: unknown, fallback: string) {
  toast.add({ title: fallback, description: getErrorMessage(err, fallback), color: 'error' })
}

async function setNotesOn(on: boolean) {
  try {
    await updateAgent.mutateAsync({ memory_notes: on })
  } catch (err) {
    failed(err, 'Could not change the setting')
  }
}

// Adding
const draft = ref('')
const draftPinned = ref(false)
async function add() {
  const content = draft.value.trim()
  if (!content) return
  try {
    await change.mutateAsync({ type: 'add', content, pinned: draftPinned.value })
    // Saving takes a moment: keep whatever was typed meanwhile.
    if (draft.value.trim() === content) {
      draft.value = ''
      draftPinned.value = false
    }
  } catch (err) {
    failed(err, 'Could not add the note')
  }
}

// Editing one note in place
const editing = ref<string | null>(null)
const editText = ref('')
function startEdit(note: AgentMemory) {
  editing.value = note.id
  editText.value = note.content
}
async function saveEdit(note: AgentMemory) {
  const content = editText.value.trim()
  if (!content || content === note.content) {
    editing.value = null
    return
  }
  try {
    await change.mutateAsync({ type: 'change', id: note.id, content })
    editing.value = null
  } catch (err) {
    failed(err, 'Could not save the note')
  }
}
async function togglePin(note: AgentMemory) {
  try {
    await change.mutateAsync({ type: 'change', id: note.id, pinned: !note.pinned })
  } catch (err) {
    failed(err, 'Could not change the note')
  }
}
async function keep(row: AgentMemory) {
  try {
    await change.mutateAsync({ type: 'keep', id: row.id })
    toast.add({ title: 'Kept as a note', description: 'Check it reads well — it is now used for everyone.', color: 'success' })
  } catch (err) {
    failed(err, 'Could not keep it')
  }
}

// Deleting (asks first)
const confirm = ref<{ type: 'delete', id: string } | { type: 'clear', kind: MemoryKind } | null>(null)
const confirmText = computed(() => {
  if (!confirm.value) return { title: '', description: '' }
  if (confirm.value.type === 'delete') return { title: 'Delete this?', description: 'It is deleted for good.' }
  return confirm.value.kind === 'note'
    ? { title: 'Delete all notes?', description: `All ${counts.value.note} notes are deleted for good.` }
    : { title: 'Delete all saved runs?', description: `All ${counts.value.legacy} saved runs from before are deleted for good. They are not used either way.` }
})
async function onConfirm() {
  const op = confirm.value
  confirm.value = null
  if (!op) return
  try {
    await change.mutateAsync(op.type === 'delete' ? { type: 'delete', id: op.id } : { type: 'clear', kind: op.kind })
  } catch (err) {
    failed(err, 'Could not delete')
  }
}
</script>

<template>
  <div class="space-y-6">
    <!-- Notes -->
    <section class="rounded-xl border border-default p-5 space-y-4">
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 class="text-sm font-semibold">
            Notes
          </h3>
          <p class="text-xs text-muted mt-0.5 max-w-xl">
            Things this agent should always know — opening hours, policies, how you like things done. Notes are used on every run, for everyone who talks to the agent, so don't write anything here that only one person should see.
          </p>
        </div>
        <USwitch
          :model-value="!!agent?.memory_notes"
          :loading="updateAgent.isPending.value"
          label="Use notes"
          data-testid="notes-switch"
          @update:model-value="setNotesOn"
        />
      </div>

      <p
        v-if="agent && !agent.memory_notes && counts.note > 0"
        class="text-xs text-amber-700 dark:text-amber-300"
      >
        Notes are off — the agent doesn't see them until you turn them on.
      </p>

      <!-- Add -->
      <div class="space-y-2">
        <UTextarea
          v-model="draft"
          :rows="2"
          :maxlength="NOTE_CHARS"
          autoresize
          placeholder="e.g. We never promise a delivery date — say “usually within 3–5 working days”."
          aria-label="New note"
          class="w-full"
          @keydown.meta.enter="add"
          @keydown.ctrl.enter="add"
        />
        <div class="flex flex-wrap items-center justify-between gap-2">
          <UCheckbox
            v-model="draftPinned"
            :disabled="pinnedCount >= PINNED_PER_AGENT"
            label="Use on every run"
            :description="`Otherwise only when it relates to the question (once there are more than a few). Up to ${PINNED_PER_AGENT}.`"
          />
          <div class="flex items-center gap-2">
            <span class="text-xs text-muted">{{ counts.note }} / {{ NOTES_PER_AGENT }}</span>
            <UButton
              size="sm"
              icon="i-lucide-plus"
              :disabled="!draft.trim() || counts.note >= NOTES_PER_AGENT"
              :loading="change.isPending.value"
              @click="add"
            >
              Add note
            </UButton>
          </div>
        </div>
      </div>

      <UInput
        v-if="counts.note > 5 || search"
        v-model="search"
        icon="i-lucide-search"
        placeholder="Search notes"
        size="sm"
        class="w-full sm:w-72"
      />

      <!-- List -->
      <div
        v-if="notesQuery.isLoading.value"
        class="space-y-2"
      >
        <USkeleton
          v-for="i in 3"
          :key="i"
          class="h-12 rounded-lg"
        />
      </div>
      <p
        v-else-if="notes.length === 0"
        class="text-sm text-muted"
      >
        {{ search ? 'No note matches.' : 'No notes yet.' }}
      </p>
      <ul
        v-else
        class="divide-y divide-default rounded-lg border border-default"
        data-testid="notes"
      >
        <li
          v-for="note in notes"
          :key="note.id"
          class="flex items-start gap-3 px-3 py-2.5"
          data-testid="note"
        >
          <UButton
            :icon="note.pinned ? 'i-lucide-pin' : 'i-lucide-pin-off'"
            size="xs"
            :color="note.pinned ? 'primary' : 'neutral'"
            variant="ghost"
            :aria-label="note.pinned ? 'Used on every run — click to use only when related' : 'Use on every run'"
            :disabled="!note.pinned && pinnedCount >= PINNED_PER_AGENT"
            @click="togglePin(note)"
          />
          <div class="flex-1 min-w-0">
            <template v-if="editing === note.id">
              <UTextarea
                v-model="editText"
                :rows="2"
                :maxlength="NOTE_CHARS"
                autoresize
                class="w-full"
                aria-label="Note text"
                @keydown.meta.enter="saveEdit(note)"
                @keydown.ctrl.enter="saveEdit(note)"
                @keydown.esc="editing = null"
              />
              <div class="flex gap-2 mt-1.5">
                <UButton
                  size="xs"
                  :loading="change.isPending.value"
                  @click="saveEdit(note)"
                >
                  Save
                </UButton>
                <UButton
                  size="xs"
                  color="neutral"
                  variant="ghost"
                  @click="editing = null"
                >
                  Cancel
                </UButton>
              </div>
            </template>
            <p
              v-else
              class="text-sm whitespace-pre-wrap wrap-break-word"
            >
              {{ note.content }}
            </p>
          </div>
          <div
            v-if="editing !== note.id"
            class="flex shrink-0"
          >
            <UButton
              icon="i-lucide-pencil"
              size="xs"
              color="neutral"
              variant="ghost"
              aria-label="Edit note"
              @click="startEdit(note)"
            />
            <UButton
              icon="i-lucide-trash-2"
              size="xs"
              color="error"
              variant="ghost"
              aria-label="Delete note"
              @click="confirm = { type: 'delete', id: note.id }"
            />
          </div>
        </li>
      </ul>
      <div class="flex items-center justify-between">
        <UButton
          v-if="notesQuery.hasNextPage.value"
          size="xs"
          color="neutral"
          variant="outline"
          :loading="notesQuery.isFetchingNextPage.value"
          @click="() => { notesQuery.fetchNextPage() }"
        >
          Load more
        </UButton>
        <UButton
          v-if="counts.note > 0"
          size="xs"
          color="error"
          variant="ghost"
          class="ml-auto"
          @click="confirm = { type: 'clear', kind: 'note' }"
        >
          Delete all notes
        </UButton>
      </div>
    </section>

    <AgentMemoryPeople :agent-id="agentId" />

    <!-- Saved runs from before -->
    <section
      v-if="counts.legacy > 0"
      class="rounded-xl border border-amber-200 dark:border-amber-800 bg-amber-50/50 dark:bg-amber-950/20 p-5 space-y-3"
      data-testid="memory-legacy"
    >
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 class="text-sm font-semibold">
            Saved runs from before — not used ({{ counts.legacy }})
          </h3>
          <p class="text-xs text-muted mt-0.5 max-w-xl">
            Until 13 Oct 2026 the agent saved every run and showed it to whoever asked something similar next — one person's details could reach another. These are no longer used{{ legacyGoneOn ? ` and are deleted on ${legacyGoneOn}` : '' }}. Keep one as a note if it says something the agent should always know.
          </p>
        </div>
        <UButton
          size="xs"
          color="neutral"
          variant="outline"
          :icon="showLegacy ? 'i-lucide-chevron-up' : 'i-lucide-chevron-down'"
          @click="showLegacy = !showLegacy"
        >
          {{ showLegacy ? 'Hide' : 'Show' }}
        </UButton>
      </div>
      <template v-if="showLegacy">
        <ul class="divide-y divide-default rounded-lg border border-default bg-default">
          <li
            v-for="row in legacy"
            :key="row.id"
            class="px-3 py-2.5 space-y-1.5"
          >
            <p class="text-xs whitespace-pre-wrap wrap-break-word line-clamp-4">
              {{ row.content }}
            </p>
            <div class="flex flex-wrap items-center gap-2 text-xs text-muted">
              <span>{{ formatTimeAgo(row.created_at) }}</span>
              <NuxtLink
                v-if="row.run_id"
                :to="`/runs/${row.run_id}`"
                class="hover:text-primary"
              >
                View run
              </NuxtLink>
              <UButton
                size="xs"
                variant="soft"
                class="ml-auto"
                :loading="change.isPending.value"
                @click="keep(row)"
              >
                Keep as a note
              </UButton>
              <UButton
                icon="i-lucide-trash-2"
                size="xs"
                color="error"
                variant="ghost"
                aria-label="Delete saved run"
                @click="confirm = { type: 'delete', id: row.id }"
              />
            </div>
          </li>
        </ul>
        <div class="flex items-center justify-between">
          <UButton
            v-if="legacyQuery.hasNextPage.value"
            size="xs"
            color="neutral"
            variant="outline"
            :loading="legacyQuery.isFetchingNextPage.value"
            @click="() => { legacyQuery.fetchNextPage() }"
          >
            Load more
          </UButton>
          <UButton
            size="xs"
            color="error"
            variant="ghost"
            class="ml-auto"
            @click="confirm = { type: 'clear', kind: 'legacy' }"
          >
            Delete all saved runs
          </UButton>
        </div>
      </template>
    </section>

    <CommonConfirmModal
      :open="!!confirm"
      :title="confirmText.title"
      :description="confirmText.description"
      subtitle="Can't be undone"
      confirm-label="Delete"
      @close="confirm = null"
      @confirm="onConfirm"
    />
  </div>
</template>
