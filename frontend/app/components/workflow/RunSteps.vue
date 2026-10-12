<script setup lang="ts">
import type { WorkflowRunOut, WorkflowStepDef } from '~/types/workflow'
import { VALUE_LESS_OPERATORS } from '~/utils/constants'

// A workflow run step by step: what each step is, where the run is, and the
// agent runs each step made (a step that ran again in a loop lists them all).
const props = defineProps<{ run: WorkflowRunOut }>()

type ChildRun = NonNullable<WorkflowRunOut['child_runs']>[number]
type StepState = 'done' | 'running' | 'waiting' | 'failed' | 'skipped' | 'pending'

const steps = computed<WorkflowStepDef[]>(() => props.run.step_defs ?? [])
const finished = computed(() => ['success', 'error', 'timeout'].includes(props.run.status))

function runsOf(step: WorkflowStepDef): ChildRun[] {
  return (props.run.child_runs ?? []).filter(r => r.workflow_step === step.step_number)
}

function stateOf(step: WorkflowStepDef): StepState {
  const n = step.step_number
  const runs = runsOf(step)
  const makesRuns = step.step_type === 'agent' || step.step_type === 'parallel'
  if (n === props.run.current_step && !finished.value) {
    if (props.run.status === 'waiting_approval') return 'waiting'
    return 'running'
  }
  if (makesRuns) {
    if (!runs.length) return n < props.run.current_step || finished.value ? 'skipped' : 'pending'
    if (runs.some(r => r.status === 'pending' || r.status === 'running')) return 'running'
    // Its latest runs decide: an earlier failed attempt may have been retried.
    const latest = runs.slice(-(step.branches?.length ?? 1))
    return latest.every(r => r.status === 'success') ? 'done' : 'failed'
  }
  if (n < props.run.current_step) return 'done'
  if (n === props.run.current_step) return props.run.status === 'success' ? 'done' : 'failed'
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

function titleOf(step: WorkflowStepDef): string {
  switch (step.step_type) {
    case 'condition': return 'Condition'
    case 'parallel': return `${step.branches?.length ?? 0} agents in parallel`
    case 'approval': return 'Approval'
    default: return step.agent_name || 'Agent'
  }
}

function iconOf(step: WorkflowStepDef): string {
  switch (step.step_type) {
    case 'condition': return 'i-lucide-git-branch'
    case 'parallel': return 'i-lucide-split'
    case 'approval': return 'i-lucide-user-check'
    default: return step.research ? 'i-lucide-telescope' : 'i-lucide-bot'
  }
}

function detailOf(step: WorkflowStepDef): string {
  if (step.step_type === 'condition' && step.condition) {
    const c = step.condition
    const value = VALUE_LESS_OPERATORS.has(c.operator) ? '' : ` "${c.value}"`
    return `If ${c.source} ${getOperatorLabel(c.operator)}${value} → step ${c.then_step}, otherwise → step ${c.else_step}`
  }
  if (step.step_type === 'approval' && step.approval) {
    return step.approval.on_reject_step
      ? `You approve to continue; a rejection goes back to step ${step.approval.on_reject_step}`
      : 'You approve to continue; a rejection stops the workflow'
  }
  if (step.step_type === 'parallel') return (step.branches ?? []).map(b => b.agent_name || 'Agent').join(' · ')
  return step.task_template ?? ''
}
</script>

<template>
  <div
    class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 overflow-hidden"
    data-testid="workflow-run-steps"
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
        v-for="(step, idx) in steps"
        :key="step.step_number"
        class="relative pl-10"
        :class="idx < steps.length - 1 ? 'pb-5' : ''"
        :data-state="stateOf(step)"
      >
        <span
          v-if="idx < steps.length - 1"
          class="absolute left-3.25 top-7 bottom-0 w-px bg-gray-200 dark:bg-gray-700"
        />
        <span
          class="absolute left-0 top-0 flex items-center justify-center size-7 rounded-full"
          :class="STATE[stateOf(step)].dot"
        >
          <UIcon
            :name="STATE[stateOf(step)].icon"
            class="size-3.5"
            :class="stateOf(step) === 'running' ? 'animate-spin' : ''"
          />
        </span>

        <div class="flex items-center gap-2 flex-wrap min-h-7">
          <UIcon
            :name="iconOf(step)"
            class="size-4 text-muted shrink-0"
          />
          <span class="text-sm font-semibold">{{ step.step_number }}. {{ titleOf(step) }}</span>
          <span
            class="text-xs font-medium"
            :class="STATE[stateOf(step)].text"
          >{{ STATE[stateOf(step)].label }}</span>
        </div>
        <p class="text-xs text-muted mt-0.5 line-clamp-2 break-words">
          {{ detailOf(step) }}
        </p>

        <!-- The agent runs this step made -->
        <div
          v-if="runsOf(step).length"
          class="mt-2 rounded-lg border border-gray-100 dark:border-gray-800 divide-y divide-gray-100 dark:divide-gray-800"
        >
          <NuxtLink
            v-for="child in runsOf(step)"
            :key="child.id"
            :to="`/runs/${child.id}`"
            class="flex items-start gap-3 px-3 py-2 hover:bg-gray-50 dark:hover:bg-gray-800/50 transition-colors"
          >
            <RunStatusBadge
              :status="child.status"
              class="shrink-0 mt-0.5"
            />
            <div class="flex-1 min-w-0">
              <p class="text-xs text-muted">
                <span class="font-medium text-default">{{ child.agent_name || 'Agent' }}</span>
                <span v-if="child.duration_ms"> · {{ formatDuration(child.duration_ms) }}</span>
                <span v-if="child.credits_used"> · {{ formatCredits(child.credits_used) }}</span>
              </p>
              <p
                v-if="child.result || child.error_message"
                class="text-sm mt-0.5 line-clamp-3 break-words"
                :class="child.error_message && !child.result ? 'text-red-600 dark:text-red-400' : ''"
              >
                {{ child.result || child.error_message }}
              </p>
            </div>
            <UIcon
              name="i-lucide-chevron-right"
              class="size-4 text-muted shrink-0 mt-0.5"
            />
          </NuxtLink>
        </div>
      </li>
    </ol>
  </div>
</template>
