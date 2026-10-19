<script setup lang="ts">
import type { EditorStep, StepAgentInfo } from '~/types/pipeline'
import { useUserTier } from '~/composables/useUserTier'
import { AGENT_PLAN_KEY } from '~/composables/useAgentPlan'
import { summaryOf, titleOf, whenWords } from '~/utils/pipelineRefs'

// One step: closed, a line saying what it does; open, its settings.
const props = defineProps<{
  step: EditorStep
  steps: EditorStep[]
  index: number
  agents: Record<string, StepAgentInfo>
  open: boolean
  /** What stops this step from being saved, in words. */
  problems: string[]
  /** Whose agents its steps may run (backend core/agent_access.step_space). */
  space?: string
}>()

const emit = defineEmits<{
  toggle: []
  move: [direction: -1 | 1]
  remove: []
  agent: [id: string, name: string, fields: string[]]
}>()

const LOOK = {
  agent: { icon: 'i-lucide-bot', kind: 'Run an agent' },
  parallel: { icon: 'i-lucide-split', kind: 'Run agents at the same time' },
  approval: { icon: 'i-lucide-user-check', kind: 'Ask me to approve' }
} as const

const look = computed(() => LOOK[props.step.step_type])
const title = computed(() => titleOf(props.step, props.agents))
const summary = computed(() => summaryOf(props.step, props.steps, props.agents))
const condition = computed(() => whenWords(props.step, props.steps))

// An agent step runs normally or as Deep Research, at a depth the plan allows.
// The agent's plan on its page; yours while it is being made.
const userTier = inject(AGENT_PLAN_KEY, null) ?? useUserTier().tier
const modes = computed(() => [
  { label: 'Agent run', value: 'agent' },
  ...RESEARCH_DEPTHS.map(d => ({
    label: `Deep research · ${d.label} (×${d.creditMultiplier} credits)`,
    value: d.value,
    disabled: (TIER_ORDER[userTier.value] ?? 0) < (TIER_ORDER[d.minTier] ?? 0)
  }))
])
const mode = computed({
  get: () => props.step.step_type === 'agent' && props.step.research ? props.step.research.depth : 'agent',
  set: (value: string) => {
    if (props.step.step_type !== 'agent') return
    // eslint-disable-next-line vue/no-mutating-props -- the step is the editor's own reactive object
    props.step.research = value === 'agent' ? null : { depth: value as 'quick' | 'standard' | 'deep' }
  }
})

const WAITS = [
  { label: '10 minutes', value: 600 },
  { label: '1 hour', value: 3600 },
  { label: '4 hours', value: 14400 },
  { label: '24 hours', value: 86400 }
]
// "none" stands for "no step": a rejection ends the run. (A select reads an empty value as cleared.)
const redoFrom = computed(() => [
  { label: 'Stop the run', value: 'none' },
  ...props.steps.slice(0, props.index).flatMap((s, i) => s.step_type === 'approval'
    ? []
    : [{ label: `Redo from step ${i + 1} · ${titleOf(s, props.agents)}`, value: s.id }])
])
const onReject = computed({
  get: () => props.step.step_type === 'approval' ? props.step.approval.on_reject ?? 'none' : 'none',
  set: (value: string) => {
    // eslint-disable-next-line vue/no-mutating-props -- the step is the editor's own reactive object
    if (props.step.step_type === 'approval') props.step.approval.on_reject = value === 'none' ? null : value
  }
})

const FAILS = {
  agent: [
    { label: 'Stop the run', value: 'stop' },
    { label: 'Continue without it', value: 'continue' }
  ],
  parallel: [
    { label: 'Stop the run', value: 'stop' },
    { label: 'Continue with the others', value: 'continue' }
  ]
}

function addBranch() {
  // eslint-disable-next-line vue/no-mutating-props -- the step is the editor's own reactive object
  if (props.step.step_type === 'parallel' && props.step.branches.length < 5) props.step.branches.push({ agent_id: '', task_template: props.index === 0 ? '{{input}}' : '{{previous}}' })
}

function removeBranch(at: number) {
  // eslint-disable-next-line vue/no-mutating-props -- the step is the editor's own reactive object
  if (props.step.step_type === 'parallel' && props.step.branches.length > 2) props.step.branches.splice(at, 1)
}
</script>

<template>
  <!-- eslint-disable vue/no-mutating-props -- the step is the editor's own reactive object -->
  <div
    class="rounded-xl border bg-default"
    :class="problems.length ? 'border-error/50' : 'border-default'"
    :data-testid="`step-${index + 1}`"
    :data-step-type="step.step_type"
  >
    <!-- Closed: what the step does, in a line -->
    <div class="flex items-start gap-3 p-3 sm:p-4">
      <span class="flex items-center justify-center size-7 shrink-0 rounded-full bg-primary/10 text-primary text-xs font-semibold tabular-nums">
        {{ index + 1 }}
      </span>
      <button
        type="button"
        class="min-w-0 flex-1 text-left"
        :aria-expanded="open"
        :aria-label="`Step ${index + 1}: ${title}`"
        @click="emit('toggle')"
      >
        <span class="flex flex-wrap items-center gap-x-2 gap-y-1">
          <UIcon
            :name="look.icon"
            class="size-4 text-muted shrink-0"
          />
          <span class="text-sm font-semibold truncate">{{ title }}</span>
          <span
            v-if="title !== look.kind"
            class="text-xs text-muted"
          >{{ look.kind }}</span>
          <UBadge
            v-if="condition"
            size="xs"
            color="info"
            variant="subtle"
            data-testid="step-condition"
          >
            {{ condition }}
          </UBadge>
        </span>
        <span
          class="block text-xs text-muted mt-1"
          data-testid="step-summary"
        >{{ summary }}</span>
        <span
          v-for="problem in problems"
          :key="problem"
          class="block text-xs text-error mt-1"
          data-testid="step-problem"
        >{{ problem }}</span>
      </button>
      <div class="flex items-center shrink-0">
        <UButton
          type="button"
          icon="i-lucide-chevron-up"
          size="xs"
          color="neutral"
          variant="ghost"
          :disabled="index === 0"
          :aria-label="`Move step ${index + 1} up`"
          @click="emit('move', -1)"
        />
        <UButton
          type="button"
          icon="i-lucide-chevron-down"
          size="xs"
          color="neutral"
          variant="ghost"
          :disabled="index === steps.length - 1"
          :aria-label="`Move step ${index + 1} down`"
          @click="emit('move', 1)"
        />
        <UButton
          type="button"
          icon="i-lucide-trash-2"
          size="xs"
          color="error"
          variant="ghost"
          :disabled="steps.length <= 1"
          :aria-label="`Remove step ${index + 1}`"
          @click="emit('remove')"
        />
        <UButton
          type="button"
          :icon="open ? 'i-lucide-chevron-up' : 'i-lucide-settings-2'"
          size="xs"
          color="neutral"
          variant="soft"
          class="ml-1"
          :aria-label="open ? `Close step ${index + 1}` : `Edit step ${index + 1}`"
          @click="emit('toggle')"
        >
          {{ open ? 'Done' : 'Edit' }}
        </UButton>
      </div>
    </div>

    <!-- Open: its settings -->
    <div
      v-if="open"
      class="border-t border-default p-3 sm:p-4 space-y-4"
    >
      <template v-if="step.step_type === 'agent'">
        <UFormField
          label="Agent"
          required
        >
          <AgentSelectMenu
            v-model="step.agent_id"
            :default-label="agents[step.agent_id]?.name"
            placeholder="Select an agent"
            single-step-only
            :space="space"
            class="w-full"
            @select="(id, name, fields) => emit('agent', id, name, fields)"
          />
        </UFormField>
        <UFormField
          label="Task"
          required
        >
          <AgentStepsTemplateInput
            v-model="step.task_template"
            :steps="steps"
            :index="index"
            :agents="agents"
            placeholder="What should this agent do?"
            :aria-label="`Task of step ${index + 1}`"
          />
        </UFormField>
        <div class="grid gap-3 sm:grid-cols-2">
          <UFormField
            label="Mode"
            :hint="step.research ? 'The result is a cited report' : undefined"
          >
            <USelect
              v-model="mode"
              :items="modes"
              value-key="value"
              class="w-full"
            />
          </UFormField>
          <UFormField label="If this step fails">
            <USelect
              v-model="step.on_error"
              :items="FAILS.agent"
              value-key="value"
              class="w-full"
            />
          </UFormField>
        </div>
      </template>

      <template v-else-if="step.step_type === 'parallel'">
        <div
          v-for="(branch, at) in step.branches"
          :key="at"
          class="rounded-lg border border-default p-3 space-y-3"
        >
          <div class="flex items-center justify-between">
            <span class="text-xs font-medium text-muted">Agent {{ at + 1 }}</span>
            <UButton
              type="button"
              icon="i-lucide-x"
              size="xs"
              color="neutral"
              variant="ghost"
              :disabled="step.branches.length <= 2"
              :aria-label="`Remove agent ${at + 1}`"
              @click="removeBranch(at)"
            />
          </div>
          <AgentSelectMenu
            v-model="branch.agent_id"
            :default-label="agents[branch.agent_id]?.name"
            placeholder="Select an agent"
            single-step-only
            :space="space"
            class="w-full"
            @select="(id, name, fields) => emit('agent', id, name, fields)"
          />
          <AgentStepsTemplateInput
            v-model="branch.task_template"
            :steps="steps"
            :index="index"
            :agents="agents"
            :rows="2"
            placeholder="What should this agent do?"
            :aria-label="`Task of agent ${at + 1} of step ${index + 1}`"
          />
        </div>
        <div class="flex flex-wrap items-end justify-between gap-3">
          <UButton
            type="button"
            icon="i-lucide-plus"
            size="xs"
            color="neutral"
            variant="outline"
            :disabled="step.branches.length >= 5"
            @click="addBranch"
          >
            Add an agent
          </UButton>
          <UFormField
            label="If one of them fails"
            class="w-full sm:w-64"
          >
            <USelect
              v-model="step.on_error"
              :items="FAILS.parallel"
              value-key="value"
              class="w-full"
            />
          </UFormField>
        </div>
      </template>

      <template v-else>
        <p class="text-xs text-muted">
          The run pauses here until you approve or reject. Nothing runs, and no credits are used, while it waits.
        </p>
        <UFormField
          label="Question (optional)"
          hint="Left empty, you are shown the result above"
        >
          <AgentStepsTemplateInput
            v-model="step.approval.message_template"
            :steps="steps"
            :index="index"
            :agents="agents"
            :rows="2"
            placeholder="e.g. Send this to the customer?"
            :aria-label="`Question of step ${index + 1}`"
          />
        </UFormField>
        <div class="grid gap-3 sm:grid-cols-2">
          <UFormField
            label="If rejected"
            hint="Your note goes to the step that is redone"
          >
            <USelect
              v-model="onReject"
              :items="redoFrom"
              value-key="value"
              class="w-full"
              aria-label="If rejected"
            />
          </UFormField>
          <UFormField
            label="If nobody answers in"
            hint="Then the run stops"
          >
            <USelect
              v-model="step.approval.timeout_seconds"
              :items="WAITS"
              value-key="value"
              class="w-full"
            />
          </UFormField>
        </div>
      </template>

      <AgentStepsWhenFields
        v-model="step.when"
        :steps="steps"
        :index="index"
        :agents="agents"
      />

      <UFormField
        label="Name (optional)"
        hint="Shown instead of the agent's name"
      >
        <UInput
          v-model="step.name"
          maxlength="60"
          placeholder="e.g. Draft"
          class="w-full sm:w-72"
        />
      </UFormField>
    </div>
  </div>
</template>
