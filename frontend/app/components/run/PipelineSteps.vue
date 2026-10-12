<script setup lang="ts">
import type { StepRun } from '~/types/run'
import type { PipelineStepDef } from '~/types/pipeline'
import { VALUE_LESS_OPERATORS } from '~/utils/constants'

// A run step by step: what each step is, where the run is, and the agent
// runs each step made (a step that ran again in a loop lists them all).
const props = defineProps<{
  steps: PipelineStepDef[]
  status: string
  currentStep: number
  childRuns: StepRun[]
}>()

type StepState = 'done' | 'running' | 'waiting' | 'failed' | 'skipped' | 'pending'

const finished = computed(() => ['success', 'error', 'timeout'].includes(props.status))

function runsOf(step: PipelineStepDef): StepRun[] {
  return props.childRuns.filter(r => r.step === step.step_number)
}

// Runs from before steps were recorded on them: which step made them is unknown.
const unplaced = computed(() => props.childRuns.filter(r => r.step == null))

function stateOf(step: PipelineStepDef): StepState {
  const n = step.step_number
  const runs = runsOf(step)
  // Without its runs, a step is judged by where the run got to.
  const makesRuns = (step.step_type === 'agent' || step.step_type === 'parallel')
    && (runs.length > 0 || !unplaced.value.length)
  if (n === props.currentStep && !finished.value) {
    if (props.status === 'waiting_approval') return 'waiting'
    return 'running'
  }
  if (makesRuns) {
    if (!runs.length) return n < props.currentStep || finished.value ? 'skipped' : 'pending'
    if (runs.some(r => r.status === 'pending' || r.status === 'running')) return 'running'
    // Its latest runs decide: an earlier failed attempt may have been retried.
    const latest = runs.slice(-(step.branches?.length ?? 1))
    return latest.every(r => r.status === 'success') ? 'done' : 'failed'
  }
  if (n < props.currentStep) return 'done'
  if (n === props.currentStep) return props.status === 'success' ? 'done' : 'failed'
  return finished.value ? 'skipped' : 'pending'
}

const STATE: Record<StepState, { label: string, icon: string, dot: string, text: string }> = {
  done: { label: 'Done', icon: 'i-lucide-check', dot: 'bg-green-500 text-white', text: 'text-green-600 dark:text-green-400' },
  running: { label: 'Running', icon: 'i-lucide-loader-circle', dot: 'bg-blue-500 text-white', text: 'text-blue-600 dark:text-blue-400' },
  waiting: { label: 'Waiting for you', icon: 'i-lucide-pause', dot: 'bg-orange-500 text-white', text: 'text-orange-600 dark:text-orange-400' },
  failed: { label: 'Failed', icon: 'i-lucide-x', dot: 'bg-red-500 text-white', text: 'text-red-600 dark:text-red-400' },
  skipped: { label: 'Not run', icon: 'i-lucide-minus', dot: 'bg-gray-200 dark:bg-gray-700 text-muted', text: 'text-muted' },
  pending: { label: 'Up next', icon: 'i-lucide-circle', dot: 'bg-gray-100 dark:bg-gray-800 text-muted', text: 'text-muted' }
}

function titleOf(step: PipelineStepDef): string {
  switch (step.step_type) {
    case 'condition': return 'Condition'
    case 'parallel': return `${step.branches?.length ?? 0} agents in parallel`
    case 'approval': return 'Approval'
    default: return step.agent_name || 'Agent'
  }
}

function iconOf(step: PipelineStepDef): string {
  switch (step.step_type) {
    case 'condition': return 'i-lucide-git-branch'
    case 'parallel': return 'i-lucide-split'
    case 'approval': return 'i-lucide-user-check'
    default: return step.research ? 'i-lucide-telescope' : 'i-lucide-bot'
  }
}

function detailOf(step: PipelineStepDef): string {
  if (step.step_type === 'condition' && step.condition) {
    const c = step.condition
    const value = VALUE_LESS_OPERATORS.has(c.operator) ? '' : ` "${c.value}"`
    return `If ${c.source} ${getOperatorLabel(c.operator)}${value} → step ${c.then_step}, otherwise → step ${c.else_step}`
  }
  if (step.step_type === 'approval' && step.approval) {
    return step.approval.on_reject_step
      ? `You approve to continue; a rejection goes back to step ${step.approval.on_reject_step}`
      : 'You approve to continue; a rejection stops the run'
  }
  if (step.step_type === 'parallel') return (step.branches ?? []).map(b => b.agent_name || 'Agent').join(' · ')
  return step.task_template ?? ''
}

// Each step worked out once per change of the run — the page refreshes every
// couple of seconds while the run is live.
const rows = computed(() => props.steps.map((step) => {
  const state = stateOf(step)
  return { step, state, look: STATE[state], runs: runsOf(step), title: titleOf(step), icon: iconOf(step), detail: detailOf(step) }
}))
</script>

<template>
  <div
    class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 overflow-hidden"
    data-testid="run-steps"
  >
    <div class="flex items-center gap-2 px-5 py-3 border-b border-gray-100 dark:border-gray-800 bg-gray-50 dark:bg-gray-800/50">
      <UIcon
        name="i-lucide-list-checks"
        class="w-4 h-4 text-violet-600 dark:text-violet-400"
      />
      <h3 class="text-sm font-semibold">
        Steps
      </h3>
    </div>

    <ol class="p-5 space-y-0">
      <li
        v-for="({ step, state, look, runs, title, icon, detail }, idx) in rows"
        :key="step.step_number"
        class="relative pl-10"
        :class="idx < steps.length - 1 ? 'pb-5' : ''"
        :data-state="state"
      >
        <span
          v-if="idx < steps.length - 1"
          class="absolute left-3.25 top-7 bottom-0 w-px bg-gray-200 dark:bg-gray-700"
        />
        <span
          class="absolute left-0 top-0 flex items-center justify-center size-7 rounded-full"
          :class="look.dot"
        >
          <UIcon
            :name="look.icon"
            class="size-3.5"
            :class="state === 'running' ? 'animate-spin' : ''"
          />
        </span>

        <div class="flex items-center gap-2 flex-wrap min-h-7">
          <UIcon
            :name="icon"
            class="size-4 text-muted shrink-0"
          />
          <span class="text-sm font-semibold">{{ step.step_number }}. {{ title }}</span>
          <span
            class="text-xs font-medium"
            :class="look.text"
          >{{ look.label }}</span>
        </div>
        <p class="text-xs text-muted mt-0.5 line-clamp-2 break-words">
          {{ detail }}
        </p>

        <!-- The agent runs this step made -->
        <RunStepRunList
          v-if="runs.length"
          :runs="runs"
          class="mt-2"
        />
      </li>
    </ol>

    <div
      v-if="unplaced.length"
      class="px-5 pb-5"
      data-testid="run-steps-unplaced"
    >
      <p class="text-xs text-muted mb-2">
        This run is from before runs were linked to their step. The runs its steps made, oldest first:
      </p>
      <RunStepRunList :runs="unplaced" />
    </div>
  </div>
</template>
