<script setup lang="ts">
import { useStartSandboxMutation, useSandboxRemainingQuery } from '~/queries/useRuns'

const props = defineProps<{
  agentId: string
  agentSystemPrompt: string
  agentTools: string[]
}>()

const toast = useToast()
const { toolFormItems } = useToolMaps()

// State
const task = ref('')
const systemPrompt = ref(props.agentSystemPrompt)
const selectedTools = ref<string[]>([...props.agentTools])
const showAdvanced = ref(false)
const sandboxRunId = ref<string | null>(null)
const streamDone = ref(false)

// Queries
const sandboxMutation = useStartSandboxMutation(props.agentId)
const { data: remainingData } = useSandboxRemainingQuery(props.agentId)

const remaining = computed(() => remainingData.value?.data?.remaining ?? 3)
const rateLimit = computed(() => remainingData.value?.data?.limit ?? 3)
const canRun = computed(() => task.value.trim().length > 0 && remaining.value > 0)

// Reset prompt/tools when agent changes
watch(() => props.agentSystemPrompt, (v) => { systemPrompt.value = v })
watch(() => props.agentTools, (v) => { selectedTools.value = [...v] })

async function onRun() {
  if (!canRun.value) return

  const body: { task: string; system_prompt_override?: string; tools_override?: string[] } = {
    task: task.value.trim(),
  }
  if (systemPrompt.value !== props.agentSystemPrompt) {
    body.system_prompt_override = systemPrompt.value
  }
  const sortedSelected = [...selectedTools.value].sort()
  const sortedOriginal = [...props.agentTools].sort()
  if (sortedSelected.length !== sortedOriginal.length || sortedSelected.some((t, i) => t !== sortedOriginal[i])) {
    body.tools_override = selectedTools.value
  }

  try {
    streamDone.value = false
    const res = await sandboxMutation.mutateAsync(body)
    sandboxRunId.value = res.data.sandbox_run_id
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to start sandbox run.'), color: 'error' })
  }
}

function onKeydown(e: KeyboardEvent) {
  if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
    e.preventDefault()
    onRun()
  }
}

function onReset() {
  sandboxRunId.value = null
  streamDone.value = false
  task.value = ''
}
</script>

<template>
  <div class="space-y-5">
    <!-- Rate limit warning -->
    <div
      v-if="remaining <= 0"
      class="flex items-center gap-2 rounded-lg bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 px-4 py-3"
    >
      <UIcon
        name="i-lucide-circle-alert"
        class="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0"
      />
      <p class="text-sm text-amber-700 dark:text-amber-300">
        You've used all {{ rateLimit }} sandbox runs this hour. Try again later.
      </p>
    </div>

    <!-- Input section -->
    <div v-if="!sandboxRunId">
      <!-- Advanced toggle -->
      <UButton
        variant="ghost"
        color="neutral"
        size="xs"
        :icon="showAdvanced ? 'i-lucide-chevron-up' : 'i-lucide-chevron-down'"
        class="mb-3"
        @click="showAdvanced = !showAdvanced"
      >
        {{ showAdvanced ? 'Hide' : 'Show' }} overrides
      </UButton>

      <div
        v-if="showAdvanced"
        class="space-y-4 mb-4"
      >
        <div>
          <label class="text-xs font-medium text-muted mb-1 block">System Prompt Override</label>
          <UTextarea
            v-model="systemPrompt"
            :rows="4"
            placeholder="Override system prompt for this test..."
            class="w-full"
          />
        </div>

        <div>
          <label class="text-xs font-medium text-muted mb-1 block">Tools</label>
          <USelectMenu
            v-model="selectedTools"
            :items="toolFormItems"
            multiple
            :placeholder="`${selectedTools.length} tool${selectedTools.length === 1 ? '' : 's'} selected`"
            value-key="value"
            class="w-full"
          />
          <p class="text-xs text-muted mt-1">
            Side-effect tools (email, Slack, S3) are blocked in sandbox.
          </p>
        </div>
      </div>

      <UTextarea
        v-model="task"
        placeholder="Test your agent with a task..."
        :rows="4"
        class="w-full"
        @keydown="onKeydown"
      />

      <div class="flex items-center justify-between mt-4">
        <div class="flex items-center gap-3">
          <UButton
            icon="i-lucide-flask-conical"
            :loading="sandboxMutation.isPending.value"
            :disabled="!canRun"
            @click="onRun"
          >
            Test Run
          </UButton>
          <span class="text-xs text-muted">
            {{ remaining }}/{{ rateLimit }} runs remaining this hour
          </span>
        </div>
        <kbd class="hidden sm:inline text-xs text-muted">
          &#8984; Enter
        </kbd>
      </div>
    </div>

    <!-- Live stream + result -->
    <div v-if="sandboxRunId">
      <div class="flex items-center justify-end mb-3">
        <UButton
          v-if="streamDone"
          variant="outline"
          color="neutral"
          size="xs"
          icon="i-lucide-rotate-ccw"
          @click="onReset"
        >
          New Test
        </UButton>
      </div>

      <AgentSandboxStream
        :key="sandboxRunId"
        :sandbox-run-id="sandboxRunId"
        @done="streamDone = true"
      />
    </div>

    <!-- Info -->
    <div class="rounded-lg bg-blue-50 dark:bg-blue-950/20 border border-blue-200 dark:border-blue-800 px-4 py-3">
      <p class="text-xs text-blue-700 dark:text-blue-300">
        Sandbox runs use the cheapest model, have no credit cost, and are not saved to history.
        Limited to {{ rateLimit }} runs per hour with a 60-second timeout.
      </p>
    </div>
  </div>
</template>
