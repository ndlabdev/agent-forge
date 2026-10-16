<script setup lang="ts">
import { runSchema, type RunForm } from '~/validations/run'
import { useStartRunMutation } from '~/queries/useRuns'
import type { ResearchAnswer, ResearchPlan } from '~/types/run'

const props = defineProps<{
  agentId?: string | null
}>()

const emit = defineEmits<{ close: [] }>()

const open = defineModel<boolean>('open', { default: false })

const toast = useToast()

const form = reactive<RunForm>({
  agent_id: props.agentId ?? '',
  task: ''
})
// The chosen agent's plan (its organization's, else yours) — what the server checks.
const { plan: userTier } = useAgentPlan(() => form.agent_id)
const files = ref<File[]>([])
const debugMode = ref(false)

const startRun = useStartRunMutation(computed(() => form.agent_id))

// Deep Research — same flow as the agent's Run tab (plan review included).
const research = useResearchLauncher(() => form.agent_id, () => form.task, {
  onStarted: () => close()
})
const { enabled: researchMode, depth: researchDepth, draft } = research
const canResearch = computed(() => !!form.agent_id && form.task.trim().length > 0)

function onStartPlan(plan: ResearchPlan, answers: ResearchAnswer[]) {
  research.start({ plan, answers })
}

watch(open, (val) => {
  if (val) {
    if (props.agentId) form.agent_id = props.agentId
    form.task = ''
    files.value = []
    debugMode.value = false
    researchMode.value = false
  }
})

watch(() => props.agentId, (val) => {
  if (val) form.agent_id = val
})

function close() {
  open.value = false
}

async function onSubmit() {
  if (researchMode.value) {
    // Enter in the form: review the plan first (the safer default).
    if (!draft.value) await research.plan()
    return
  }
  try {
    const res = await startRun.mutateAsync({
      task: form.task.trim(),
      files: files.value.length > 0 ? files.value : undefined,
      debug: debugMode.value
    })
    close()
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
</script>

<template>
  <UModal
    v-model:open="open"
    title="New Run"
    :dismissible="!startRun.isPending.value && !research.starting.value"
    :ui="{ content: researchMode ? 'sm:max-w-3xl' : undefined, footer: 'justify-between' }"
    @after:leave="emit('close')"
  >
    <template #body>
      <UForm
        id="run-form"
        :schema="runSchema"
        :state="form"
        class="space-y-4"
        @submit="onSubmit"
      >
        <UFormField
          label="Agent"
          name="agent_id"
          required
        >
          <AgentSelectMenu
            v-model="form.agent_id"
            placeholder="Select an agent..."
            class="w-full"
          />
        </UFormField>

        <UFormField
          label="Task"
          name="task"
          required
        >
          <UTextarea
            v-model="form.task"
            placeholder="Describe the task you want this agent to perform..."
            :rows="4"
            class="w-full"
            autofocus
          />
          <template #hint>
            Max 10,000 characters
          </template>
        </UFormField>

        <RunResearchToggle
          v-model:enabled="researchMode"
          v-model:depth="researchDepth"
        />

        <CommonFileDropZone
          v-if="!researchMode"
          v-model:files="files"
          :tier="userTier"
        />
        <p
          v-else
          class="text-xs text-muted"
        >
          Uses {{ research.selectedDepth.value.creditMultiplier }}× the agent model's credits · runs in the background.
          <template v-if="researchDepth === 'quick'">
            For comparisons or full market data, choose Standard.
          </template>
        </p>
      </UForm>

      <RunResearchPlanEditor
        v-if="researchMode && draft"
        :draft="draft"
        :starting="research.starting.value"
        :replanning="research.planning.value"
        @start="onStartPlan"
        @replan="research.plan"
        @discard="research.discard"
      />
    </template>

    <template #footer>
      <span v-if="researchMode" />
      <label
        v-else
        class="flex items-center gap-2 cursor-pointer"
      >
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
      <div class="flex gap-3">
        <UButton
          color="neutral"
          variant="outline"
          @click="close"
        >
          Cancel
        </UButton>
        <template v-if="researchMode">
          <UButton
            variant="ghost"
            color="neutral"
            icon="i-lucide-telescope"
            :loading="research.starting.value && !draft"
            :disabled="!canResearch || !!draft"
            title="Skip the review — the plan is made and run in one go"
            @click="research.start()"
          >
            Start now
          </UButton>
          <UButton
            type="submit"
            form="run-form"
            icon="i-lucide-list-checks"
            :loading="research.planning.value && !draft"
            :disabled="!canResearch || !!draft"
          >
            Review plan
          </UButton>
        </template>
        <UButton
          v-else
          type="submit"
          form="run-form"
          icon="i-lucide-play"
          :loading="startRun.isPending.value"
        >
          Run Agent
        </UButton>
      </div>
    </template>
  </UModal>
</template>
