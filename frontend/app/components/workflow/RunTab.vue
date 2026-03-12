<script setup lang="ts">
import { useStartWorkflowRunMutation } from '~/queries/useWorkflows'
import { useCreditsQuery } from '~/queries/useCredits'

const props = defineProps<{
  workflowId: string
}>()

const toast = useToast()
const startRun = useStartWorkflowRunMutation(props.workflowId)
const { data: credits } = useCreditsQuery()
const input = ref('')
const files = ref<File[]>([])

const hasCredits = computed(() => credits.value > 0)
const canRun = computed(() => input.value.trim().length > 0 && hasCredits.value)

async function onRun() {
  if (!canRun.value) return
  try {
    const res = await startRun.mutateAsync(input.value.trim())
    input.value = ''
    files.value = []
    await navigateTo(`/workflows/runs/${res.data.id}`)
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to start workflow run.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  }
}

function onKeydown(e: KeyboardEvent) {
  if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
    e.preventDefault()
    onRun()
  }
}
</script>

<template>
  <div
    v-if="!hasCredits"
    class="flex items-center gap-2 rounded-lg bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 px-4 py-3 mb-4"
  >
    <UIcon
      name="i-lucide-circle-alert"
      class="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0"
    />
    <p class="text-sm text-amber-700 dark:text-amber-300">
      You have no credits remaining.
      <NuxtLink
        to="/settings/billing"
        class="font-medium underline underline-offset-2"
      >
        Add credits
      </NuxtLink>
      to run this workflow.
    </p>
  </div>

  <p class="text-sm text-muted mb-3">
    Provide the input for this workflow. It will be available as
    <code
      class="px-1 py-0.5 rounded bg-gray-100 dark:bg-gray-800 text-xs"
      v-text="'{{input}}'"
    />
    in step templates.
  </p>

  <UTextarea
    v-model="input"
    placeholder="Describe the task or provide input data..."
    :rows="5"
    class="w-full"
    @keydown="onKeydown"
  />

  <CommonFileDropZone
    v-model:files="files"
    class="mt-3"
  />

  <div class="flex items-center justify-between mt-4">
    <UButton
      icon="i-lucide-play"
      :loading="startRun.isPending.value"
      :disabled="!canRun"
      @click="onRun"
    >
      Run Workflow
    </UButton>
    <kbd class="hidden sm:inline text-xs text-muted">
      ⌘ Enter
    </kbd>
  </div>
</template>
