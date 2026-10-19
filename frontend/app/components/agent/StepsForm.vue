<script setup lang="ts">
import type { AgentStepsData, EditorStep, PipelineStepDef, StepAgentInfo } from '~/types/pipeline'
import { agentStepsSchema } from '~/validations/pipeline'
import { blankStep, problemsOf, toEditorStep, toPayloadStep, usersOf } from '~/utils/pipelineRefs'

// An agent with steps: its name, and the steps it runs from the top down.
// Each step shows a line saying what it does; its settings open on demand.
const props = withDefaults(defineProps<{
  initial?: { name?: string, description?: string | null, steps?: PipelineStepDef[], is_public?: boolean }
  loading?: boolean
  nameLabel?: string
  namePlaceholder?: string
  submitLabel?: string
  /** An existing agent's space: 'personal' or its organization's id. Making one: chosen in the form. */
  space?: string
}>(), {
  nameLabel: 'Agent name',
  namePlaceholder: 'Research & Summarize Pipeline',
  submitLabel: 'Save steps'
})

const emit = defineEmits<{
  submit: [data: AgentStepsData]
}>()

const form = reactive({
  name: props.initial?.name ?? '',
  description: props.initial?.description ?? '',
  is_public: props.initial?.is_public ?? false,
  org_agent: false
})
// Whose agent it is: an existing one's; making one, yours or (not for a viewer) the
// organization's — its steps then run the organization's agents (backend step_space).
const { org, role: orgRole } = useOrgRole()
const canMakeOrgAgent = computed(() => !props.space && !!org.value && orgRole.value !== 'viewer')
const space = computed(() => props.space ?? (form.org_agent && org.value ? org.value.id : 'personal'))
watch(() => form.org_agent, () => {
  // The agents picked were of the other space: they can't be its steps.
  for (const step of steps) {
    if (step.step_type === 'agent') step.agent_id = ''
    else if (step.step_type === 'parallel') for (const branch of step.branches) branch.agent_id = ''
  }
})
const steps = reactive<EditorStep[]>(props.initial?.steps?.length
  ? props.initial.steps.map(toEditorStep)
  : [blankStep('agent', true)])

// What is known about the agents the steps run: their names, and the fields of
// a structured answer (seeded from what the server sent, added to as agents are picked).
const agents = reactive<Record<string, StepAgentInfo>>({})
for (const step of props.initial?.steps ?? []) {
  for (const ref of [step, ...(step.branches ?? [])]) {
    if (ref.agent_id && ref.agent_name) agents[ref.agent_id] = { name: ref.agent_name, fields: ref.output_fields ?? [] }
  }
}
function onAgent(id: string, name: string, fields: string[]) {
  agents[id] = { name, fields }
}

// Which steps are open. A new agent starts with its one step open; an existing one closed.
const open = reactive(new Set<string>(props.initial?.steps?.length ? [] : steps.map(s => s.id)))
function toggle(id: string) {
  if (open.has(id)) {
    open.delete(id)
    visited.add(id)
  } else {
    open.add(id)
  }
}

const ADD = [
  { type: 'agent', icon: 'i-lucide-bot', label: 'Run an agent', hint: 'One of your agents does a task' },
  { type: 'parallel', icon: 'i-lucide-split', label: 'Run agents at the same time', hint: 'Several agents work on it at once' },
  { type: 'approval', icon: 'i-lucide-user-check', label: 'Ask me to approve', hint: 'The run waits for your yes or no' }
] as const

function addStep(type: EditorStep['step_type']) {
  const step = blankStep(type, steps.length === 0)
  // An approval most often sends a rejection back to the step it follows.
  const above = steps[steps.length - 1]
  if (step.step_type === 'approval' && above && above.step_type !== 'approval') step.approval.on_reject = above.id
  steps.push(step)
  open.add(step.id)
}

function move(index: number, direction: -1 | 1) {
  const target = index + direction
  if (target < 0 || target >= steps.length) return
  const [step] = steps.splice(index, 1)
  steps.splice(target, 0, step!)
}

// Removing a step other steps use: say which, first.
const removing = ref<{ index: number, users: number[] } | null>(null)
function askRemove(index: number) {
  if (steps.length <= 1) return
  const users = usersOf(steps[index]!.id, steps)
  if (users.length) removing.value = { index, users }
  else remove(index)
}
function remove(index: number) {
  open.delete(steps[index]!.id)
  steps.splice(index, 1)
  removing.value = null
}
const removingText = computed(() => {
  if (!removing.value) return ''
  const users = removing.value.users.map(n => `step ${n}`)
  const who = users.length === 1 ? users[0] : `${users.slice(0, -1).join(', ')} and ${users[users.length - 1]}`
  return `${who![0]!.toUpperCase()}${who!.slice(1)} use${users.length === 1 ? 's' : ''} what this step makes. After removing it you will be shown where to fix that.`
})

// What stops the steps from being saved. Steps that were just laid out (a new
// agent, a recipe) aren't nagged before they have been looked at: a step shows
// its problems once it was opened and closed again, or once saving was tried.
// An agent that is already saved shows them at once.
const tried = ref(!!props.initial?.name)
const visited = reactive(new Set<string>())
const problems = computed(() => problemsOf(steps))
function problemsAt(index: number): string[] {
  const id = steps[index]!.id
  if (!tried.value && (open.has(id) || !visited.has(id))) return []
  return problems.value.filter(p => p.index === index).map(p => p.message)
}
const general = computed(() => problems.value.filter(p => p.index === -1).map(p => p.message))

// What one run is expected to cost, while the steps can be priced.
const { api } = useApi()
const estimate = ref<number | null>(null)
const payloadSteps = computed(() => steps.map(toPayloadStep))
watchDebounced(payloadSteps, async (current) => {
  if (problems.value.length) {
    estimate.value = null
    return
  }
  try {
    const res = await api<{ data: { credits: number } }>('/agents/steps/estimate', {
      method: 'POST', body: { pipeline: current, org_agent: space.value !== 'personal' }
    })
    if (current === payloadSteps.value) estimate.value = res.data.credits
  } catch {
    estimate.value = null // starting a run still checks the credits
  }
}, { debounce: 600, immediate: true, deep: true })

function onSubmit() {
  tried.value = true
  const first = problems.value.find(p => p.index >= 0)
  if (problems.value.length) {
    if (first) open.add(steps[first.index]!.id)
    return
  }
  emit('submit', {
    name: form.name, description: form.description, is_public: form.is_public, steps: [...steps],
    ...(canMakeOrgAgent.value ? { org_agent: form.org_agent } : {})
  })
}
</script>

<template>
  <UForm
    :schema="agentStepsSchema"
    :state="form"
    class="space-y-6"
    data-testid="steps-form"
    @submit="onSubmit"
    @error="tried = true"
  >
    <!-- Checked as it is typed: an error that only went away on leaving the field
         moved the page under the pointer, and the next click missed. -->
    <UFormField
      :label="nameLabel"
      name="name"
      required
      eager-validation
    >
      <UInput
        v-model="form.name"
        :placeholder="namePlaceholder"
        class="w-full"
      />
    </UFormField>

    <UFormField
      v-if="canMakeOrgAgent"
      label="Whose agent"
      name="org_agent"
      :description="form.org_agent
        ? `${org?.name}'s: it runs on the organization's credits, its steps run the organization's agents, and it can be shared.`
        : 'Yours: its steps run your own agents.'"
    >
      <div class="flex items-center gap-3">
        <USwitch v-model="form.org_agent" />
        <span class="text-sm">{{ form.org_agent ? org?.name : 'Yours' }}</span>
      </div>
    </UFormField>

    <UFormField
      label="Description"
      name="description"
    >
      <UTextarea
        v-model="form.description"
        placeholder="What does this agent do?"
        :rows="2"
        class="w-full"
      />
    </UFormField>

    <UFormField
      label="Visibility"
      name="is_public"
      :help="form.is_public ? 'Listed in the Marketplace. Anyone who clones it also gets a copy of each agent its steps use — their prompts and settings included.' : undefined"
    >
      <div class="flex items-center gap-3">
        <USwitch v-model="form.is_public" />
        <span class="text-sm">{{ form.is_public ? 'Public' : 'Private' }}</span>
      </div>
    </UFormField>

    <div class="space-y-3">
      <div class="flex items-end justify-between gap-3">
        <div>
          <p class="text-sm font-medium">
            Steps
          </p>
          <p class="text-xs text-muted mt-0.5">
            They run from the top down. Each can use what the steps above it made.
          </p>
        </div>
        <p
          v-if="estimate !== null"
          class="text-xs text-muted tabular-nums shrink-0"
          data-testid="steps-estimate"
        >
          ≈ {{ estimate }} credit{{ estimate === 1 ? '' : 's' }} per run
        </p>
      </div>

      <AgentStepsStepCard
        v-for="(step, index) in steps"
        :key="step.id"
        :step="step"
        :steps="steps"
        :index="index"
        :agents="agents"
        :open="open.has(step.id)"
        :problems="problemsAt(index)"
        :space="space"
        @toggle="toggle(step.id)"
        @move="move(index, $event)"
        @remove="askRemove(index)"
        @agent="onAgent"
      />

      <p
        v-for="message in general"
        :key="message"
        class="text-xs text-error"
      >
        {{ message }}
      </p>

      <div
        v-if="steps.length < 20"
        class="grid gap-2 sm:grid-cols-3"
        data-testid="add-step"
      >
        <button
          v-for="option in ADD"
          :key="option.type"
          type="button"
          class="flex items-start gap-2.5 rounded-lg border border-dashed border-default px-3 py-2.5 text-left hover:bg-elevated/60 transition-colors"
          @click="addStep(option.type)"
        >
          <UIcon
            :name="option.icon"
            class="size-4 text-muted mt-0.5 shrink-0"
          />
          <span class="min-w-0">
            <span class="block text-sm font-medium">+ {{ option.label }}</span>
            <span class="block text-xs text-muted">{{ option.hint }}</span>
          </span>
        </button>
      </div>
    </div>

    <div class="flex items-center justify-end gap-3 pt-2">
      <p
        v-if="tried && problems.length"
        class="text-xs text-error mr-auto"
        data-testid="steps-blocked"
      >
        {{ problems.length }} thing{{ problems.length === 1 ? '' : 's' }} to fix before this can be saved — marked in red above.
      </p>
      <UButton
        type="button"
        color="neutral"
        variant="outline"
        @click="$router.back()"
      >
        Cancel
      </UButton>
      <UButton
        type="submit"
        :loading="loading"
      >
        {{ submitLabel }}
      </UButton>
    </div>

    <CommonConfirmModal
      :open="!!removing"
      title="Remove this step?"
      :subtitle="removing ? `Step ${removing.index + 1}` : ''"
      :description="removingText"
      confirm-label="Remove"
      confirm-color="error"
      @close="removing = null"
      @confirm="removing && remove(removing.index)"
    />
  </UForm>
</template>
