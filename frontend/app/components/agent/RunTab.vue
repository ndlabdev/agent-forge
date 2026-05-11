<script setup lang="ts">
import { useStartRunMutation } from '~/queries/useRuns'
import { useCreditsQuery } from '~/queries/useCredits'
import { useUserTier } from '~/composables/useUserTier'

const props = defineProps<{
  agentId: string
}>()

const toast = useToast()
const startRun = useStartRunMutation(props.agentId)
const { data: credits } = useCreditsQuery()
const { tier: userTier } = useUserTier()
const task = ref('')
const files = ref<File[]>([])
const debugMode = ref(false)

const hasCredits = computed(() => credits.value > 0)
const canRun = computed(() => task.value.trim().length > 0 && hasCredits.value)

async function onRun() {
  if (!canRun.value) return
  try {
    const res = await startRun.mutateAsync({
      task: task.value.trim(),
      files: files.value.length > 0 ? files.value : undefined,
      debug: debugMode.value
    })
    task.value = ''
    files.value = []
    await navigateTo(`/runs/${res.data.id}`)
  } catch (err: unknown) {
    const code = getErrorCode(err)
    const msg = getErrorMessage(err, 'Failed to start run.')
    const title = code === 'IMAGE_LIMIT_EXCEEDED' || code === 'IMAGE_SIZE_EXCEEDED'
      ? 'Image limit'
      : 'Error'
    toast.add({ title, description: msg, color: 'error' })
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
      to run this agent.
    </p>
  </div>

  <UTextarea
    v-model="task"
    placeholder="Research the latest trends in AI agents and summarize them..."
    :rows="5"
    class="w-full"
    @keydown="onKeydown"
  />

  <CommonFileDropZone
    v-model:files="files"
    :tier="userTier"
    class="mt-3"
  />

  <div class="flex items-center justify-between mt-4">
    <div class="flex items-center gap-4">
      <UButton
        icon="i-lucide-play"
        :loading="startRun.isPending.value"
        :disabled="!canRun"
        @click="onRun"
      >
        Run Agent
      </UButton>
      <label class="flex items-center gap-2 cursor-pointer">
        <USwitch
          v-model="debugMode"
          size="xs"
        />
        <span class="text-xs text-muted flex items-center gap-1">
          <UIcon
            name="i-lucide-bug"
            class="size-3"
          />
          Debug
        </span>
      </label>
    </div>
    <kbd class="hidden sm:inline text-xs text-muted">
      ⌘ Enter
    </kbd>
  </div>
</template>
