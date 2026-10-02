<script setup lang="ts">
import {
  useExamplesQuery,
  useExampleSuggestionsQuery,
  useCreateExampleMutation,
  useUpdateExampleMutation,
  useDeleteExampleMutation
} from '~/queries/useExamples'

const props = defineProps<{ agentId: string }>()

const toast = useToast()

const { data, isLoading } = useExamplesQuery(() => props.agentId)
const examples = computed(() => data.value?.data ?? [])
const { data: suggestionData } = useExampleSuggestionsQuery(() => props.agentId)
const suggestions = computed(() => suggestionData.value?.data ?? [])

const createMutation = useCreateExampleMutation()
const updateMutation = useUpdateExampleMutation()
const deleteMutation = useDeleteExampleMutation()

const expanded = ref<string | null>(null)
const addingRunId = ref<string | null>(null)
const deleteTarget = ref<string | null>(null)

async function onAdd(runId: string) {
  addingRunId.value = runId
  try {
    await createMutation.mutateAsync({ agentId: props.agentId, runId })
    toast.add({ title: 'Example added', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to add example.'), color: 'error' })
  } finally {
    addingRunId.value = null
  }
}

async function onToggle(exampleId: string, isActive: boolean) {
  try {
    await updateMutation.mutateAsync({ agentId: props.agentId, exampleId, isActive })
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to update example.'), color: 'error' })
  }
}

async function onConfirmDelete() {
  const exampleId = deleteTarget.value
  if (!exampleId) return
  deleteTarget.value = null
  try {
    await deleteMutation.mutateAsync({ agentId: props.agentId, exampleId })
    toast.add({ title: 'Example deleted', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to delete example.'), color: 'error' })
  }
}
</script>

<template>
  <div class="space-y-6">
    <p class="text-sm text-muted">
      When a new task is similar to an example, the agent sees how that task was handled and follows the same
      approach. Changes take effect on the next run — no training needed.
    </p>

    <!-- Suggestions: thumbs-up runs not yet used -->
    <div
      v-if="suggestions.length"
      class="rounded-xl border border-primary-200 dark:border-primary-900 bg-primary-50/50 dark:bg-primary-950/20 p-4"
    >
      <div class="flex items-center gap-2 mb-3">
        <UIcon
          name="i-lucide-thumbs-up"
          class="size-4 text-primary"
        />
        <h3 class="text-sm font-semibold">
          Suggested from your 👍 runs
        </h3>
      </div>
      <ul class="space-y-2">
        <li
          v-for="s in suggestions"
          :key="s.run_id"
          class="flex items-start gap-3 rounded-lg bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-800 p-3"
        >
          <div class="flex-1 min-w-0">
            <p class="text-sm font-medium line-clamp-1">
              {{ s.task }}
            </p>
            <p class="text-xs text-muted line-clamp-2 mt-0.5">
              {{ s.result_preview }}
            </p>
          </div>
          <UButton
            icon="i-lucide-plus"
            size="xs"
            variant="soft"
            :loading="addingRunId === s.run_id"
            @click="onAdd(s.run_id)"
          >
            Add
          </UButton>
        </li>
      </ul>
    </div>

    <!-- Loading -->
    <div
      v-if="isLoading"
      class="space-y-3"
    >
      <USkeleton
        v-for="i in 3"
        :key="i"
        class="h-20 rounded-xl"
      />
    </div>

    <!-- Empty -->
    <div
      v-else-if="examples.length === 0"
      class="rounded-xl border border-gray-200 dark:border-gray-800 bg-gray-50 dark:bg-gray-800/50 py-10 px-6 flex flex-col items-center justify-center gap-3 text-center"
    >
      <div class="flex items-center justify-center w-12 h-12 rounded-xl bg-gray-100 dark:bg-gray-800">
        <UIcon
          name="i-lucide-graduation-cap"
          class="w-6 h-6 text-muted"
        />
      </div>
      <p class="text-sm text-muted max-w-sm">
        No examples yet. Open a successful run and choose <span class="font-medium">Use as example</span>,
        or rate runs 👍 to get suggestions here.
      </p>
    </div>

    <!-- Examples -->
    <ul
      v-else
      class="space-y-3"
    >
      <li
        v-for="ex in examples"
        :key="ex.id"
        class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4"
        :class="{ 'opacity-60': !ex.is_active }"
      >
        <div class="flex items-start gap-3">
          <button
            type="button"
            class="flex-1 min-w-0 text-left"
            :aria-expanded="expanded === ex.id"
            @click="expanded = expanded === ex.id ? null : ex.id"
          >
            <p
              class="text-sm font-medium"
              :class="expanded === ex.id ? 'whitespace-pre-line' : 'line-clamp-2'"
            >
              {{ ex.task }}
            </p>
          </button>
          <USwitch
            :model-value="ex.is_active"
            size="sm"
            :aria-label="ex.is_active ? 'Disable example' : 'Enable example'"
            @update:model-value="onToggle(ex.id, $event)"
          />
          <UButton
            icon="i-lucide-trash-2"
            size="xs"
            color="error"
            variant="ghost"
            aria-label="Delete example"
            @click="deleteTarget = ex.id"
          />
        </div>

        <div
          v-if="expanded === ex.id"
          class="mt-3 space-y-3 text-sm"
        >
          <div v-if="ex.approach">
            <p class="text-xs font-semibold text-muted uppercase tracking-wide mb-1">
              Approach
            </p>
            <pre class="text-xs whitespace-pre-wrap break-words font-mono bg-gray-50 dark:bg-gray-800/50 rounded-lg p-3">{{ ex.approach }}</pre>
          </div>
          <div>
            <p class="text-xs font-semibold text-muted uppercase tracking-wide mb-1">
              Answer
            </p>
            <p class="whitespace-pre-line break-words line-clamp-12">
              {{ ex.answer }}
            </p>
          </div>
        </div>

        <div class="flex items-center gap-3 mt-3 text-xs text-muted">
          <span class="inline-flex items-center gap-1">
            <UIcon
              name="i-lucide-clock"
              class="w-3 h-3"
            />
            {{ formatTimeAgo(ex.created_at) }}
          </span>
          <NuxtLink
            v-if="ex.run_id"
            :to="`/runs/${ex.run_id}`"
            class="inline-flex items-center gap-1 hover:text-primary transition-colors"
          >
            <UIcon
              name="i-lucide-external-link"
              class="w-3 h-3"
            />
            View run
          </NuxtLink>
          <UTooltip
            v-if="!ex.is_indexed"
            text="Waiting for indexing — not used until the embedding is created"
          >
            <span class="inline-flex items-center gap-1 text-amber-600 dark:text-amber-400">
              <UIcon
                name="i-lucide-hourglass"
                class="w-3 h-3"
              />
              Not indexed
            </span>
          </UTooltip>
        </div>
      </li>
    </ul>

    <CommonConfirmModal
      :open="deleteTarget !== null"
      title="Delete example?"
      description="The agent will stop using this run as an example. The run itself is kept."
      confirm-label="Delete"
      @close="deleteTarget = null"
      @confirm="onConfirmDelete"
    />
  </div>
</template>
