<script setup lang="ts">
import { useMemoriesQuery, useDeleteMemoryMutation, useClearMemoriesMutation } from '~/queries/useMemories'

const props = defineProps<{ agentId: string }>()

const page = ref(1)
const toast = useToast()

const { data, isLoading } = useMemoriesQuery(() => props.agentId, page)
const memories = computed(() => data.value?.data ?? [])
const total = computed(() => data.value?.total ?? 0)
const totalPages = computed(() => Math.ceil(total.value / 10))

const deleteMutation = useDeleteMemoryMutation()
const clearMutation = useClearMemoriesMutation()

// Confirm dialog
const showConfirm = ref(false)
const confirmAction = ref<{ type: 'delete' | 'clear', memoryId?: string } | null>(null)

function askDelete(memoryId: string) {
  confirmAction.value = { type: 'delete', memoryId }
  showConfirm.value = true
}

function askClear() {
  confirmAction.value = { type: 'clear' }
  showConfirm.value = true
}

function closeConfirm() {
  showConfirm.value = false
}

function clearConfirmData() {
  confirmAction.value = null
}

async function onConfirm() {
  if (!confirmAction.value) return
  closeConfirm()

  try {
    if (confirmAction.value.type === 'delete' && confirmAction.value.memoryId) {
      await deleteMutation.mutateAsync({
        agentId: props.agentId,
        memoryId: confirmAction.value.memoryId
      })
      toast.add({ title: 'Memory deleted', color: 'success' })
    } else if (confirmAction.value.type === 'clear') {
      await clearMutation.mutateAsync(props.agentId)
      page.value = 1
      toast.add({ title: 'All memories cleared', color: 'success' })
    }
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Operation failed.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

const confirmTitle = computed(() =>
  confirmAction.value?.type === 'clear' ? 'Clear all memories?' : 'Delete memory?'
)
const confirmDescription = computed(() =>
  confirmAction.value?.type === 'clear'
    ? 'This will permanently delete all memories for this agent, including vector embeddings. This cannot be undone.'
    : 'This memory will be permanently deleted. This cannot be undone.'
)
</script>

<template>
  <div>
    <div class="flex items-center justify-between mb-4">
      <div>
        <h3 class="text-base font-semibold">
          Agent Memory
        </h3>
        <p class="text-sm text-muted mt-0.5">
          {{ total }} memor{{ total === 1 ? 'y' : 'ies' }} stored from past runs
        </p>
      </div>
      <UButton
        v-if="total > 0"
        icon="i-lucide-trash-2"
        size="sm"
        color="error"
        variant="soft"
        :loading="clearMutation.isPending.value"
        @click="askClear"
      >
        Clear All
      </UButton>
    </div>

    <!-- Loading -->
    <div
      v-if="isLoading"
      class="space-y-3"
    >
      <USkeleton
        v-for="i in 3"
        :key="i"
        class="h-24 rounded-xl"
      />
    </div>

    <!-- Empty state -->
    <div
      v-else-if="memories.length === 0"
      class="rounded-xl border border-gray-200 dark:border-gray-800 bg-gray-50 dark:bg-gray-800/50 py-10 flex flex-col items-center justify-center gap-3"
    >
      <div class="flex items-center justify-center w-12 h-12 rounded-xl bg-gray-100 dark:bg-gray-800">
        <UIcon
          name="i-lucide-brain"
          class="w-6 h-6 text-muted"
        />
      </div>
      <p class="text-sm text-muted">
        No memories yet. Run the agent to build its memory.
      </p>
    </div>

    <!-- Memory list -->
    <div
      v-else
      class="space-y-3"
    >
      <div
        v-for="mem in memories"
        :key="mem.id"
        class="group rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 transition-shadow hover:shadow-sm"
      >
        <div class="flex items-start justify-between gap-3">
          <div class="flex-1 min-w-0">
            <p class="text-sm whitespace-pre-line break-words line-clamp-4">
              {{ mem.content }}
            </p>
          </div>
          <UButton
            icon="i-lucide-trash-2"
            size="xs"
            color="error"
            variant="ghost"
            class="opacity-0 group-hover:opacity-100 transition-opacity shrink-0"
            :loading="deleteMutation.isPending.value"
            @click="askDelete(mem.id)"
          />
        </div>
        <div class="flex items-center gap-3 mt-3 text-xs text-muted">
          <span class="inline-flex items-center gap-1">
            <UIcon
              name="i-lucide-clock"
              class="w-3 h-3"
            />
            {{ formatTimeAgo(mem.created_at) }}
          </span>
          <NuxtLink
            v-if="mem.run_id"
            :to="`/runs/${mem.run_id}`"
            class="inline-flex items-center gap-1 hover:text-primary transition-colors"
          >
            <UIcon
              name="i-lucide-external-link"
              class="w-3 h-3"
            />
            View run
          </NuxtLink>
          <span class="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-gray-100 dark:bg-gray-800">
            {{ mem.memory_type }}
          </span>
        </div>
      </div>

      <!-- Pagination -->
      <div
        v-if="totalPages > 1"
        class="flex items-center justify-center gap-2 pt-2"
      >
        <UButton
          icon="i-lucide-chevron-left"
          size="xs"
          variant="ghost"
          color="neutral"
          :disabled="page <= 1"
          @click="page--"
        />
        <span class="text-xs text-muted tabular-nums">
          Page {{ page }} of {{ totalPages }}
        </span>
        <UButton
          icon="i-lucide-chevron-right"
          size="xs"
          variant="ghost"
          color="neutral"
          :disabled="page >= totalPages"
          @click="page++"
        />
      </div>
    </div>

    <!-- Confirm dialog -->
    <UModal
      :open="showConfirm"
      @close="closeConfirm"
      @after:leave="clearConfirmData"
    >
      <template #header>
        <h3 class="text-base font-semibold">
          {{ confirmTitle }}
        </h3>
      </template>
      <template #body>
        <p class="text-sm text-muted">
          {{ confirmDescription }}
        </p>
      </template>
      <template #footer>
        <div class="flex justify-end gap-2">
          <UButton
            color="neutral"
            variant="outline"
            @click="closeConfirm"
          >
            Cancel
          </UButton>
          <UButton
            color="error"
            @click="onConfirm"
          >
            {{ confirmAction?.type === 'clear' ? 'Clear All' : 'Delete' }}
          </UButton>
        </div>
      </template>
    </UModal>
  </div>
</template>
