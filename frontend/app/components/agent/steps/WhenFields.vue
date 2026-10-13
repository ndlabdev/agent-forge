<script setup lang="ts">
import type { EditorStep, StepAgentInfo, WhenDef, WhenOperator } from '~/types/pipeline'
import { agentName, parseSource, sourceOf } from '~/utils/pipelineRefs'

// "Only run this step when…": what one of the steps above made, compared with
// a value. When it doesn't hold the step is skipped and the run goes on below.
const props = defineProps<{
  steps: EditorStep[]
  index: number
  agents: Record<string, StepAgentInfo>
}>()

const when = defineModel<WhenDef | null>({ required: true })

/** Everything above that can be looked at, as (label, stored reference). */
const sources = computed(() => props.steps.slice(0, props.index).flatMap((step, i) => {
  const at = `Step ${i + 1}`
  const whole = { label: '', value: sourceOf({ kind: 'step', stepId: step.id }), structured: false }
  if (step.step_type === 'approval') return [{ ...whole, label: `${at} · the decision` }]
  if (step.step_type === 'parallel') {
    return [
      { ...whole, label: `${at} · all their results` },
      ...step.branches.map((b, n) => ({
        label: `${at} · ${agentName(b.agent_id, props.agents)}`,
        value: sourceOf({ kind: 'step', stepId: step.id, branch: n + 1 }),
        structured: false
      }))
    ]
  }
  return [
    // A field of a structured answer first: it is the dependable thing to compare.
    ...(props.agents[step.agent_id]?.fields ?? []).map(field => ({
      label: `${at} · ${field}`,
      value: sourceOf({ kind: 'step', stepId: step.id, field }),
      structured: true
    })),
    { ...whole, label: `${at} · what ${agentName(step.agent_id, props.agents)} answered` }
  ]
}))

const OPERATORS: { label: string, value: WhenOperator }[] = [
  { label: 'is', value: 'is' },
  { label: 'is not', value: 'is_not' },
  { label: 'contains', value: 'contains' },
  { label: 'doesn\'t contain', value: 'not_contains' },
  { label: 'has a result', value: 'has_result' },
  { label: 'has no result', value: 'no_result' }
]

const enabled = computed({
  get: () => !!when.value,
  set: (on: boolean) => {
    when.value = on ? { source: sources.value[0]?.value ?? '', operator: 'is', value: '' } : null
  }
})
const needsValue = computed(() => when.value?.operator !== 'has_result' && when.value?.operator !== 'no_result')
// Free text is matched by its words: say so where a structured field would be surer.
const onFreeText = computed(() => {
  if (!when.value || !needsValue.value) return false
  const ref = parseSource(when.value.source)
  const step = props.steps.find(s => s.id === ref?.stepId)
  return !!ref && !ref.field && step?.step_type !== 'approval'
})
</script>

<template>
  <div
    v-if="index > 0"
    class="rounded-lg border border-default p-3 space-y-3"
  >
    <USwitch
      v-model="enabled"
      label="Only run this step when…"
      size="sm"
      :ui="{ label: 'text-sm font-medium' }"
    />
    <template v-if="when">
      <div class="grid gap-2 sm:grid-cols-[minmax(0,1.4fr)_minmax(0,0.9fr)_minmax(0,1fr)]">
        <USelect
          v-model="when.source"
          :items="sources"
          value-key="value"
          placeholder="Choose a step above"
          aria-label="What the condition looks at"
          class="w-full"
        />
        <USelect
          v-model="when.operator"
          :items="OPERATORS"
          value-key="value"
          aria-label="How it is compared"
          class="w-full"
        />
        <UInput
          v-if="needsValue"
          v-model="when.value"
          placeholder="e.g. billing"
          aria-label="What it is compared with"
          class="w-full"
        />
      </div>
      <p class="text-xs text-muted">
        Otherwise this step is skipped and the run goes on with the step below.
        <template v-if="onFreeText">
          Matching looks at words, not meaning — “not approved” still contains “approved”. For a choice that must be right, give the agent above a fixed answer format (Structured output) and pick its field here.
        </template>
      </p>
    </template>
  </div>
</template>
