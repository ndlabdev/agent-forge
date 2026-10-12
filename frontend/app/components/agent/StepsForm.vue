<script setup lang="ts">
import type { PipelineStepDef } from '~/types/pipeline'
import { useUserTier } from '~/composables/useUserTier'
import { agentStepsSchema, type AgentStepsData, type PipelineStepForm } from '~/validations/pipeline'
import { CONDITION_OPERATORS, VALUE_LESS_OPERATORS } from '~/utils/constants'

const props = withDefaults(defineProps<{
  initial?: { name?: string, description?: string | null, steps?: PipelineStepDef[], is_public?: boolean }
  loading?: boolean
  nameLabel?: string
  namePlaceholder?: string
  submitLabel?: string
}>(), {
  nameLabel: 'Agent name',
  namePlaceholder: 'Research & Summarize Pipeline',
  submitLabel: 'Save steps'
})

const emit = defineEmits<{
  submit: [data: AgentStepsData]
}>()

// Track agent names for pipeline preview (seeded from backend response,
// including agents referenced inside parallel branches)
const agentNameMap = reactive<Record<string, string>>({})
for (const s of props.initial?.steps ?? []) {
  if (s.agent_id && s.agent_name) agentNameMap[s.agent_id] = s.agent_name
  for (const b of s.branches ?? []) {
    if (b.agent_id && b.agent_name) agentNameMap[b.agent_id] = b.agent_name
  }
}

function mapInitialStep(s: PipelineStepDef): PipelineStepForm {
  if (s.step_type === 'condition' && s.condition) {
    return {
      step_type: 'condition' as const,
      condition: {
        source: s.condition.source,
        operator: s.condition.operator,
        value: s.condition.value,
        then_step: s.condition.then_step,
        else_step: s.condition.else_step
      }
    }
  }
  if (s.step_type === 'approval' && s.approval) {
    return {
      step_type: 'approval' as const,
      approval: {
        message_template: s.approval.message_template,
        timeout_seconds: s.approval.timeout_seconds,
        on_reject_step: s.approval.on_reject_step ?? null
      }
    }
  }
  if (s.step_type === 'parallel') {
    return {
      step_type: 'parallel' as const,
      on_error: s.on_error ?? 'stop',
      branches: (s.branches ?? []).map(b => ({
        agent_id: b.agent_id,
        task_template: b.task_template
      }))
    }
  }
  return {
    step_type: 'agent' as const,
    agent_id: s.agent_id ?? '',
    task_template: s.task_template ?? '',
    on_error: s.on_error ?? 'stop',
    research: s.research ?? null
  }
}

// Agent steps run normally or as Deep Research at a depth the plan allows.
const { tier: userTier } = useUserTier()
const stepModeItems = computed(() => [
  { label: 'Agent run', value: 'agent' },
  ...RESEARCH_DEPTHS.map(d => ({
    label: `Deep research · ${d.label} (×${d.creditMultiplier} credits)`,
    value: d.value,
    disabled: (TIER_ORDER[userTier.value] ?? 0) < (TIER_ORDER[d.minTier] ?? 0)
  }))
])

function stepMode(step: PipelineStepForm): string {
  return step.step_type === 'agent' && step.research ? step.research.depth : 'agent'
}

function setStepMode(step: PipelineStepForm, mode: string) {
  if (step.step_type !== 'agent') return
  step.research = mode === 'agent' ? null : { depth: mode as 'quick' | 'standard' | 'deep' }
}

const form = reactive<AgentStepsData>({
  name: props.initial?.name ?? '',
  description: props.initial?.description ?? '',
  steps: props.initial?.steps?.map(mapInitialStep) ?? [
    { step_type: 'agent' as const, agent_id: '', task_template: '', on_error: 'stop' as const }
  ],
  is_public: props.initial?.is_public ?? false
})

function addAgentStep() {
  form.steps.push({ step_type: 'agent', agent_id: '', task_template: '', on_error: 'stop' })
}

function addConditionStep() {
  form.steps.push({
    step_type: 'condition',
    condition: { source: '', operator: 'contains', value: '', then_step: 1, else_step: 1 }
  })
}

function addParallelStep() {
  form.steps.push({
    step_type: 'parallel',
    on_error: 'stop',
    branches: [
      { agent_id: '', task_template: '' },
      { agent_id: '', task_template: '' }
    ]
  })
}

function addApprovalStep() {
  form.steps.push({
    step_type: 'approval',
    approval: { message_template: '', timeout_seconds: 3600, on_reject_step: null }
  })
}

const APPROVAL_TIMEOUTS = [
  { label: '10 minutes', value: 600 },
  { label: '1 hour', value: 3600 },
  { label: '4 hours', value: 14400 },
  { label: '24 hours', value: 86400 }
]

function addBranch(step: PipelineStepForm) {
  if (step.step_type !== 'parallel') return
  if (step.branches.length >= 5) return
  step.branches.push({ agent_id: '', task_template: '' })
}

function removeBranch(step: PipelineStepForm, branchIdx: number) {
  if (step.step_type !== 'parallel') return
  if (step.branches.length <= 2) return
  step.branches.splice(branchIdx, 1)
}

function removeStep(idx: number) {
  if (form.steps.length <= 1) return
  form.steps.splice(idx, 1)
}

function moveStep(idx: number, dir: -1 | 1) {
  const target = idx + dir
  if (target < 0 || target >= form.steps.length) return
  const temp = form.steps[idx]!
  form.steps[idx] = form.steps[target]!
  form.steps[target] = temp
}

function getAgentName(agentId: string): string {
  return agentNameMap[agentId] ?? ''
}

function onAgentSelect(id: string, name: string) {
  agentNameMap[id] = name
}

// Step number options for condition branching — memoize on count only
const stepCount = computed(() => form.steps.length)
const stepNumberOptions = computed(() =>
  Array.from({ length: stepCount.value }, (_, idx) => ({ label: `Step ${idx + 1}`, value: idx + 1 }))
)
// 0 stands for "no step": a rejection ends the run.
const rejectStepOptions = computed(() => [
  { label: 'Stop the run', value: 0 },
  ...stepNumberOptions.value.map(o => ({ label: `Go to ${o.label}`, value: o.value }))
])
</script>

<template>
  <UForm
    :schema="agentStepsSchema"
    :state="form"
    class="space-y-6"
    @submit="emit('submit', { ...form })"
  >
    <UFormField
      :label="nameLabel"
      name="name"
      required
    >
      <UInput
        v-model="form.name"
        :placeholder="namePlaceholder"
        class="w-full"
      />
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
        <USwitch
          v-model="form.is_public"
          data-testid="steps-public-switch"
        />
        <span class="text-sm">{{ form.is_public ? 'Public' : 'Private' }}</span>
      </div>
    </UFormField>

    <!-- Steps pipeline -->
    <div class="space-y-4">
      <div class="flex items-center justify-between">
        <label class="text-sm font-medium">Pipeline Steps</label>
        <div class="flex items-center gap-1">
          <UButton
            icon="i-lucide-plus"
            size="xs"
            variant="outline"
            color="neutral"
            :disabled="form.steps.length >= 20"
            @click="addAgentStep"
          >
            Agent Step
          </UButton>
          <UButton
            icon="i-lucide-git-branch"
            size="xs"
            variant="outline"
            color="warning"
            :disabled="form.steps.length >= 20"
            @click="addConditionStep"
          >
            Condition
          </UButton>
          <UButton
            icon="i-lucide-split"
            size="xs"
            variant="outline"
            color="info"
            :disabled="form.steps.length >= 20"
            @click="addParallelStep"
          >
            Parallel
          </UButton>
          <UButton
            icon="i-lucide-user-check"
            size="xs"
            variant="outline"
            color="success"
            :disabled="form.steps.length >= 20"
            @click="addApprovalStep"
          >
            Approval
          </UButton>
        </div>
      </div>

      <!-- Pipeline preview bar -->
      <div
        v-if="form.steps.length > 1"
        class="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-elevated overflow-x-auto"
      >
        <template
          v-for="(step, idx) in form.steps"
          :key="idx"
        >
          <UIcon
            v-if="idx > 0"
            name="i-lucide-arrow-right"
            class="w-3.5 h-3.5 text-muted/50 shrink-0"
          />
          <!-- Agent step pill -->
          <span
            v-if="step.step_type === 'agent'"
            class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs font-medium shrink-0"
            :class="step.agent_id ? 'bg-violet-100 dark:bg-violet-900/40 text-violet-700 dark:text-violet-300' : 'bg-default text-muted'"
          >
            <UIcon
              name="i-lucide-bot"
              class="w-3 h-3 shrink-0"
            />
            {{ step.agent_id ? getAgentName(step.agent_id) || 'Agent' : `Step ${idx + 1}` }}
          </span>
          <!-- Condition step pill -->
          <span
            v-else-if="step.step_type === 'condition'"
            class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs font-medium shrink-0 bg-amber-100 dark:bg-amber-900/40 text-amber-700 dark:text-amber-300"
          >
            <UIcon
              name="i-lucide-git-branch"
              class="w-3 h-3 shrink-0"
            />
            If/Else
          </span>
          <!-- Approval step pill -->
          <span
            v-else-if="step.step_type === 'approval'"
            class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs font-medium shrink-0 bg-emerald-100 dark:bg-emerald-900/40 text-emerald-700 dark:text-emerald-300"
          >
            <UIcon
              name="i-lucide-user-check"
              class="w-3 h-3 shrink-0"
            />
            Approval
          </span>
          <!-- Parallel step pill -->
          <span
            v-else
            class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs font-medium shrink-0 bg-sky-100 dark:bg-sky-900/40 text-sky-700 dark:text-sky-300"
          >
            <UIcon
              name="i-lucide-split"
              class="w-3 h-3 shrink-0"
            />
            {{ step.step_type === 'parallel' ? `${step.branches.length}× parallel` : 'Step' }}
          </span>
        </template>
      </div>

      <!-- Step cards -->
      <div class="relative space-y-0">
        <div
          v-for="(step, idx) in form.steps"
          :key="idx"
          class="relative"
        >
          <!-- Vertical connector -->
          <div
            v-if="idx > 0"
            class="flex justify-center py-1"
          >
            <div class="flex flex-col items-center">
              <div class="w-px h-3 bg-border" />
              <UIcon
                name="i-lucide-chevron-down"
                class="w-4 h-4 text-muted/60 -my-1"
              />
              <div class="w-px h-1 bg-border" />
            </div>
          </div>

          <!-- Step card -->
          <div
            class="rounded-xl border p-4 space-y-3"
            :class="step.step_type === 'condition'
              ? 'border-amber-200 dark:border-amber-800 bg-amber-50/50 dark:bg-amber-950/20'
              : 'border-default bg-default'"
          >
            <div class="flex items-center justify-between">
              <div class="flex items-center gap-2">
                <span
                  class="flex items-center justify-center w-6 h-6 rounded-full text-xs font-bold"
                  :class="step.step_type === 'condition'
                    ? 'bg-amber-100 dark:bg-amber-900/40 text-amber-700 dark:text-amber-300'
                    : 'bg-violet-100 dark:bg-violet-900/40 text-violet-700 dark:text-violet-300'"
                >
                  {{ idx + 1 }}
                </span>
                <UBadge
                  :color="step.step_type === 'condition' ? 'warning' : step.step_type === 'parallel' ? 'info' : step.step_type === 'approval' ? 'success' : 'primary'"
                  variant="subtle"
                  size="xs"
                >
                  {{ step.step_type === 'condition' ? 'Condition' : step.step_type === 'parallel' ? 'Parallel' : step.step_type === 'approval' ? 'Approval' : 'Agent' }}
                </UBadge>
                <span
                  v-if="step.step_type === 'agent'"
                  class="text-xs font-semibold text-muted"
                >
                  {{ step.agent_id ? getAgentName(step.agent_id) || 'Select agent' : 'Configure step' }}
                </span>
              </div>
              <div class="flex items-center gap-0.5">
                <UTooltip
                  arrow
                  text="Move up"
                >
                  <UButton
                    icon="i-lucide-chevron-up"
                    size="xs"
                    variant="ghost"
                    color="neutral"
                    :disabled="idx === 0"
                    @click="moveStep(idx, -1)"
                  />
                </UTooltip>
                <UTooltip
                  arrow
                  text="Move down"
                >
                  <UButton
                    icon="i-lucide-chevron-down"
                    size="xs"
                    variant="ghost"
                    color="neutral"
                    :disabled="idx === form.steps.length - 1"
                    @click="moveStep(idx, 1)"
                  />
                </UTooltip>
                <UTooltip
                  arrow
                  text="Remove step"
                >
                  <UButton
                    icon="i-lucide-trash-2"
                    size="xs"
                    variant="ghost"
                    color="error"
                    :disabled="form.steps.length <= 1"
                    @click="removeStep(idx)"
                  />
                </UTooltip>
              </div>
            </div>

            <!-- Agent step fields -->
            <template v-if="step.step_type === 'agent'">
              <UFormField
                label="Agent"
                :name="`steps.${idx}.agent_id`"
                required
              >
                <AgentSelectMenu
                  v-model="step.agent_id"
                  :default-label="agentNameMap[step.agent_id ?? '']"
                  placeholder="Select an agent"
                  single-step-only
                  class="w-full"
                  @select="onAgentSelect"
                />
              </UFormField>

              <UFormField
                label="Task Template"
                :name="`steps.${idx}.task_template`"
                required
              >
                <UTextarea
                  v-model="step.task_template"
                  placeholder="Use {{input}} for the task you give the agent, {{step_1.result}} for previous step results"
                  :rows="3"
                  class="w-full text-sm"
                />
              </UFormField>

              <UFormField
                label="Mode"
                :name="`steps.${idx}.research`"
                :hint="step.research ? 'The step\'s result is a cited report' : undefined"
              >
                <USelect
                  :model-value="stepMode(step)"
                  :items="stepModeItems"
                  value-key="value"
                  label-key="label"
                  class="w-full"
                  @update:model-value="setStepMode(step, $event as string)"
                />
              </UFormField>

              <UFormField
                label="On Error"
                :name="`steps.${idx}.on_error`"
              >
                <USelect
                  v-model="step.on_error"
                  :items="[
                    { label: 'Stop the run', value: 'stop' },
                    { label: 'Skip and continue', value: 'skip' }
                  ]"
                  value-key="value"
                  label-key="label"
                  class="w-full"
                />
              </UFormField>
            </template>

            <!-- Condition step fields -->
            <template v-if="step.step_type === 'condition' && step.condition">
              <UFormField
                label="Source"
                :name="`steps.${idx}.condition.source`"
                required
                hint="e.g. {{step_1.result}}"
              >
                <UInput
                  v-model="step.condition.source"
                  placeholder="{{step_1.result}}"
                  class="w-full text-sm"
                />
              </UFormField>

              <UFormField
                label="Operator"
                :name="`steps.${idx}.condition.operator`"
                required
              >
                <USelect
                  v-model="step.condition.operator"
                  :items="[...CONDITION_OPERATORS]"
                  value-key="value"
                  label-key="label"
                  class="w-full"
                />
              </UFormField>

              <UFormField
                v-if="!VALUE_LESS_OPERATORS.has(step.condition.operator)"
                label="Value"
                :name="`steps.${idx}.condition.value`"
              >
                <UInput
                  v-model="step.condition.value"
                  :placeholder="step.condition.operator === 'regex_match' ? 'Regular expression pattern' : 'Value to compare against'"
                  class="w-full text-sm"
                />
              </UFormField>

              <div class="grid grid-cols-2 gap-3">
                <UFormField
                  label="If True → Go to"
                  :name="`steps.${idx}.condition.then_step`"
                  required
                >
                  <USelect
                    v-model="step.condition.then_step"
                    :items="stepNumberOptions"
                    value-key="value"
                    label-key="label"
                    class="w-full"
                  />
                </UFormField>

                <UFormField
                  label="If False → Go to"
                  :name="`steps.${idx}.condition.else_step`"
                  required
                >
                  <USelect
                    v-model="step.condition.else_step"
                    :items="stepNumberOptions"
                    value-key="value"
                    label-key="label"
                    class="w-full"
                  />
                </UFormField>
              </div>

              <!-- Condition summary -->
              <div class="flex items-center gap-2 rounded-lg bg-amber-100/50 dark:bg-amber-900/20 px-3 py-2 text-xs text-amber-700 dark:text-amber-300">
                <UIcon
                  name="i-lucide-info"
                  class="size-3.5 shrink-0"
                />
                <span>
                  If source <strong>{{ getOperatorLabel(step.condition.operator) }}</strong>
                  <template v-if="!VALUE_LESS_OPERATORS.has(step.condition.operator)">
                    "{{ step.condition.value || '...' }}"
                  </template>
                  → Step {{ step.condition.then_step }}, else → Step {{ step.condition.else_step }}
                </span>
              </div>
            </template>

            <!-- Approval step fields -->
            <template v-if="step.step_type === 'approval'">
              <p class="text-xs text-muted">
                The run pauses here until you approve or reject. Nothing runs, and no credits are used, while it waits.
              </p>

              <UFormField
                label="What to approve"
                :name="`steps.${idx}.approval.message_template`"
                required
              >
                <UTextarea
                  v-model="step.approval.message_template"
                  placeholder="Send this draft to the customer? {{step_1.result}}"
                  :rows="3"
                  class="w-full text-sm"
                />
              </UFormField>

              <div class="grid grid-cols-2 gap-3">
                <UFormField
                  label="Wait up to"
                  :name="`steps.${idx}.approval.timeout_seconds`"
                  hint="Then the run stops"
                >
                  <USelect
                    v-model="step.approval.timeout_seconds"
                    :items="APPROVAL_TIMEOUTS"
                    value-key="value"
                    label-key="label"
                    class="w-full"
                  />
                </UFormField>

                <UFormField
                  label="If rejected"
                  :name="`steps.${idx}.approval.on_reject_step`"
                >
                  <USelect
                    :model-value="step.approval.on_reject_step ?? 0"
                    :items="rejectStepOptions"
                    value-key="value"
                    label-key="label"
                    class="w-full"
                    @update:model-value="step.approval.on_reject_step = ($event as number) || null"
                  />
                </UFormField>
              </div>
            </template>

            <!-- Parallel step fields -->
            <template v-if="step.step_type === 'parallel'">
              <p class="text-xs text-muted">
                All branches run concurrently; their results are combined for the next step.
              </p>

              <div
                v-for="(branch, bIdx) in step.branches"
                :key="bIdx"
                class="rounded-lg border border-default bg-elevated/40 p-3 space-y-2"
              >
                <div class="flex items-center justify-between">
                  <span class="text-xs font-semibold text-muted">Branch {{ bIdx + 1 }}</span>
                  <UButton
                    icon="i-lucide-trash-2"
                    size="xs"
                    variant="ghost"
                    color="error"
                    :disabled="step.branches.length <= 2"
                    @click="removeBranch(step, bIdx)"
                  />
                </div>
                <UFormField
                  :name="`steps.${idx}.branches.${bIdx}.agent_id`"
                  required
                >
                  <AgentSelectMenu
                    v-model="branch.agent_id"
                    :default-label="agentNameMap[branch.agent_id ?? '']"
                    placeholder="Select an agent"
                    single-step-only
                    class="w-full"
                    @select="onAgentSelect"
                  />
                </UFormField>
                <UFormField
                  :name="`steps.${idx}.branches.${bIdx}.task_template`"
                  required
                >
                  <UTextarea
                    v-model="branch.task_template"
                    placeholder="Use {{input}} or {{step_N.result}}"
                    :rows="2"
                    class="w-full text-sm"
                  />
                </UFormField>
              </div>

              <div class="flex items-center justify-between gap-2">
                <UButton
                  icon="i-lucide-plus"
                  size="xs"
                  variant="soft"
                  :disabled="step.branches.length >= 5"
                  @click="addBranch(step)"
                >
                  Add branch
                </UButton>
                <USelect
                  v-model="step.on_error"
                  :items="[
                    { label: 'Stop on branch error', value: 'stop' },
                    { label: 'Continue on error', value: 'skip' }
                  ]"
                  value-key="value"
                  label-key="label"
                  size="xs"
                  class="w-48"
                />
              </div>
            </template>
          </div>
        </div>
      </div>

      <p class="text-xs text-muted">
        Use
        <code
          class="px-1 py-0.5 rounded bg-elevated"
          v-text="'{{input}}'"
        />
        to reference the task you give the agent, and
        <code
          class="px-1 py-0.5 rounded bg-elevated"
          v-text="'{{step_N.result}}'"
        />
        to reference a previous step's output.
        A step runs at most 5 times in one run (when a condition or a rejected approval sends the run back), and a very long result is shortened to 24,000 characters when it is passed to a later step.
      </p>
    </div>

    <div class="flex justify-end gap-3 pt-2">
      <UButton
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
  </UForm>
</template>
