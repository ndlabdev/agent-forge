<script setup lang="ts">
import type { EditorStep, StepAgentInfo } from '~/types/pipeline'
import { agentName, sourceOf, toDisplay, toStored, type StepRef } from '~/utils/pipelineRefs'

// A text that can use what the steps above made. It is stored with steps
// named by id and shown with the numbers they have now; the Insert buttons
// put a reference in without anyone typing braces.
const props = defineProps<{
  /** The steps in their current order, and where the step this text belongs to stands. */
  steps: EditorStep[]
  index: number
  agents: Record<string, StepAgentInfo>
  placeholder?: string
  rows?: number
  ariaLabel?: string
}>()

const stored = defineModel<string>({ required: true })

const shown = computed({
  get: () => toDisplay(stored.value, props.steps),
  set: (text: string) => { stored.value = toStored(text, props.steps) }
})

const box = ref<{ textareaRef?: HTMLTextAreaElement }>()

function insert(token: string) {
  const area = box.value?.textareaRef
  const at = area ? area.selectionStart : shown.value.length
  const end = area ? area.selectionEnd : at
  const before = shown.value.slice(0, at)
  const spacer = before && !/\s$/.test(before) ? ' ' : ''
  shown.value = before + spacer + token + shown.value.slice(end)
  nextTick(() => {
    const caret = at + spacer.length + token.length
    area?.focus()
    area?.setSelectionRange(caret, caret)
  })
}

function refToken(ref: StepRef): string {
  return toDisplay(`{{${sourceOf(ref)}}}`, props.steps)
}

/** What each step above can give: its result, the fields of a structured answer, each agent of a parallel step. */
const above = computed(() => props.steps.slice(0, props.index).map((step, i) => {
  const label = `Step ${i + 1}`
  if (step.step_type === 'approval') {
    return { label, items: [{ label: 'The decision (approved or rejected)', onSelect: () => insert(refToken({ kind: 'step', stepId: step.id })) }] }
  }
  if (step.step_type === 'parallel') {
    return {
      label,
      items: [
        { label: 'All their results', onSelect: () => insert(refToken({ kind: 'step', stepId: step.id })) },
        ...step.branches.map((b, n) => ({
          label: `Only ${agentName(b.agent_id, props.agents)}`,
          onSelect: () => insert(refToken({ kind: 'step', stepId: step.id, branch: n + 1 }))
        }))
      ]
    }
  }
  return {
    label,
    items: [
      { label: `Result of ${agentName(step.agent_id, props.agents)}`, onSelect: () => insert(refToken({ kind: 'step', stepId: step.id })) },
      ...(props.agents[step.agent_id]?.fields ?? []).map(field => ({
        label: `Field: ${field}`,
        onSelect: () => insert(refToken({ kind: 'step', stepId: step.id, field }))
      }))
    ]
  }
}))

const menu = computed(() => above.value.map(group => [
  { label: group.label, type: 'label' as const },
  ...group.items
]))
</script>

<template>
  <div>
    <UTextarea
      ref="box"
      v-model="shown"
      :placeholder="placeholder"
      :rows="rows ?? 3"
      :aria-label="ariaLabel"
      class="w-full text-sm"
    />
    <div class="flex flex-wrap items-center gap-1.5 mt-1.5">
      <span class="text-xs text-muted">Insert:</span>
      <UButton
        type="button"
        size="xs"
        color="neutral"
        variant="soft"
        @click="insert('{{input}}')"
      >
        The task
      </UButton>
      <UButton
        v-if="index > 0"
        type="button"
        size="xs"
        color="neutral"
        variant="soft"
        @click="insert('{{previous}}')"
      >
        Result above
      </UButton>
      <UDropdownMenu
        v-if="menu.length"
        :items="menu"
      >
        <UButton
          type="button"
          size="xs"
          color="neutral"
          variant="soft"
          trailing-icon="i-lucide-chevron-down"
        >
          A step above
        </UButton>
      </UDropdownMenu>
    </div>
  </div>
</template>
