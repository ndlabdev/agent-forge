<script setup lang="ts">
import type { AgentDraft, EvalRunDetailOut } from '~/types/eval'
import { lineDiff } from '~/utils/lineDiff'
import { getErrorMessage } from '~/utils/error'
import { DRAFT_FIELD_LABELS } from '~/utils/evalCases'

// An eval of settings that were not saved: what they were, how the prompt
// differs from the agent's now, and saving them (a new version of the agent).
const props = defineProps<{ agentId: string, evalRun: EvalRunDetailOut }>()
const toast = useToast()

const { data: agentData } = useAgentQuery(() => props.agentId)
const agent = computed(() => agentData.value?.data ?? null)
const updateAgent = useUpdateAgentMutation(() => props.agentId)

// A test of a Prompt Library version (docs/PROMPT_LIBRARY_PLAN.md §7.5):
// it is released from the prompt, not saved into the agent.
const libraryTest = computed(() => (props.evalRun.draft as { prompt?: { template_id: string, version: number } } | null)?.prompt ?? null)
const draft = computed<AgentDraft>(() => {
  const { prompt: _tag, ...settings } = (props.evalRun.draft ?? {}) as AgentDraft & { prompt?: unknown }
  return settings
})
const fields = computed(() => (Object.keys(draft.value) as (keyof AgentDraft)[]).map(f => DRAFT_FIELD_LABELS[f] ?? f))

// Already what the agent has: nothing left to save.
const saved = computed(() => {
  const a = agent.value
  if (!a) return false
  const d = draft.value
  return (d.system_prompt === undefined || d.system_prompt === a.system_prompt)
    && (d.model_preference === undefined || d.model_preference === a.model_preference)
    && (d.tools === undefined || JSON.stringify(d.tools) === JSON.stringify(a.tools))
    && (d.max_steps === undefined || d.max_steps === a.max_steps)
    && (d.max_budget === undefined || Number(d.max_budget) === Number(a.max_budget))
})
// The agent was saved since the test began: saving these settings replaces those fields.
const changedSince = computed(() => !!agent.value && props.evalRun.agent_version != null
  && agent.value.version !== props.evalRun.agent_version)
const promptLinked = computed(() => !!agent.value?.prompt_template_id && draft.value.system_prompt !== undefined)

const showPrompt = ref(false)
const promptLines = computed(() => showPrompt.value && draft.value.system_prompt !== undefined
  ? lineDiff(agent.value?.system_prompt ?? '', draft.value.system_prompt)
  : [])

const finished = computed(() => ['completed', 'partial'].includes(props.evalRun.status))
const confirming = ref(false)

async function onSave() {
  try {
    await updateAgent.mutateAsync({ ...draft.value })
    confirming.value = false
    toast.add({ title: 'Settings saved to the agent', description: 'Saved as a new version — Version History can undo it.', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Could not save', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <div
    class="rounded-lg border border-info/40 bg-info/5 p-3 space-y-2 text-sm"
    data-testid="eval-draft"
  >
    <div class="flex flex-wrap items-center gap-2">
      <UIcon
        name="i-lucide-flask-conical"
        class="size-4 text-info shrink-0"
      />
      <span v-if="libraryTest">
        <strong>A Prompt Library version tested</strong> — v{{ libraryTest.version }} of its prompt, with this agent's values.
        <span class="text-toned">Nothing was released.</span>
      </span>
      <span v-else>
        <strong>Unsaved changes tested</strong> — {{ fields.join(', ') }}.
        <span class="text-toned">The agent itself was not changed.</span>
      </span>
      <div class="ml-auto flex items-center gap-1">
        <UButton
          v-if="draft.system_prompt !== undefined && !libraryTest"
          size="xs"
          color="neutral"
          variant="ghost"
          :icon="showPrompt ? 'i-lucide-chevron-up' : 'i-lucide-chevron-down'"
          @click="showPrompt = !showPrompt"
        >
          {{ showPrompt ? 'Hide prompt changes' : 'Prompt changes' }}
        </UButton>
        <UButton
          v-if="libraryTest"
          size="xs"
          :to="`/prompt-library/${libraryTest.template_id}#versions`"
        >
          Open the prompt
        </UButton>
        <UBadge
          v-else-if="saved"
          color="success"
          variant="subtle"
          size="sm"
        >
          Saved
        </UBadge>
        <UButton
          v-else
          size="xs"
          :disabled="!finished"
          data-testid="eval-draft-save"
          @click="confirming = true"
        >
          Save these settings
        </UButton>
      </div>
    </div>
    <p
      v-if="promptLinked && !libraryTest"
      class="text-xs text-amber-700 dark:text-amber-300"
    >
      This agent's instructions come from the Prompt Library; for this test they were replaced by the system prompt tested here.
    </p>
    <div
      v-if="showPrompt"
      class="max-h-80 overflow-auto rounded border border-default bg-default p-2 font-mono text-xs"
    >
      <div
        v-for="(line, i) in promptLines"
        :key="i"
        class="whitespace-pre-wrap px-1"
        :class="{
          'bg-success/15': line.kind === 'added',
          'bg-error/15 line-through text-muted': line.kind === 'removed',
          'text-dimmed italic text-center': line.kind === 'fold',
          'text-muted': line.kind === 'same'
        }"
      >
        {{ line.kind === 'added' ? '+ ' : line.kind === 'removed' ? '− ' : line.kind === 'fold' ? '' : '  ' }}{{ line.kind === 'fold' ? `… ${line.text} …` : (line.text || ' ') }}
      </div>
    </div>

    <CommonConfirmModal
      :open="confirming"
      title="Save these settings?"
      :subtitle="fields.join(', ')"
      confirm-color="primary"
      :description="changedSince
        ? `The agent was saved again after this test began (now v${agent?.version}, tested against v${evalRun.agent_version}). Saving replaces ${fields.join(', ')} with what was tested; the rest stays as it is now. It is saved as a new version you can restore from.`
        : `The agent gets the ${fields.join(', ')} that were tested. It is saved as a new version you can restore from.`"
      confirm-label="Save"
      :loading="updateAgent.isPending.value"
      @close="confirming = false"
      @confirm="onSave"
    />
  </div>
</template>
