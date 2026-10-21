<script setup lang="ts">
import { useEvalSuitesQuery, useEvalDraftEstimateMutation, useStartEvalRunMutation } from '~/queries/useEvals'
import type { EvalEstimate } from '~/queries/useEvals'
import type { AgentDraft } from '~/types/eval'
import { DRAFT_FIELD_LABELS } from '~/utils/evalCases'
import { getErrorMessage } from '~/utils/error'
import { useUserQuery } from '~/queries/useUser'

// Run a test suite with the settings in the form, before saving them: the
// agent is not changed, and its other users keep getting the saved settings.
const props = defineProps<{ open: boolean, agentId: string, draft: AgentDraft | null, promptLinked?: boolean }>()
const emit = defineEmits<{ close: [], started: [{ suiteId: string, runId: string }], suites: [] }>()
const toast = useToast()

const { data: userData } = useUserQuery()
const paid = computed(() => (userData.value?.data?.tier ?? 'free') !== 'free')
const { data: suitesData, isLoading } = useEvalSuitesQuery(() => props.agentId)
const suites = computed(() => suitesData.value?.data ?? [])
const suiteId = ref<string | undefined>(undefined)
watch(suites, (list) => {
  if (!list.some(s => s.id === suiteId.value)) suiteId.value = list[0]?.id
}, { immediate: true })

const estimateDraft = useEvalDraftEstimateMutation(() => props.agentId)
const startRun = useStartEvalRunMutation(() => props.agentId)
const estimate = ref<EvalEstimate | null>(null)
const problem = ref<string | null>(null)

// The estimate says what differs from the saved agent — or that nothing does.
// (Only the answer to the latest question counts.)
let asked = 0
watch(() => [props.open, suiteId.value, props.draft, paid.value] as const, async ([open, id, draft, isPaid]) => {
  const mine = ++asked
  estimate.value = null
  problem.value = null
  if (!open || !id || !draft || !isPaid) return
  try {
    const res = await estimateDraft.mutateAsync({ suiteId: id, draft })
    if (mine === asked) estimate.value = res.data
  } catch (err: unknown) {
    if (mine === asked) problem.value = getErrorMessage(err)
  }
}, { immediate: true })

const changed = computed(() => (estimate.value?.draft_fields ?? []).map(f => DRAFT_FIELD_LABELS[f] ?? f))

async function onRun() {
  if (!suiteId.value || !props.draft) return
  try {
    const res = await startRun.mutateAsync({ suiteId: suiteId.value, draft: props.draft })
    toast.add({ title: 'Testing your changes', description: 'Nothing is saved until you choose to.', color: 'success' })
    emit('started', { suiteId: suiteId.value, runId: res.data.id })
  } catch (err: unknown) {
    toast.add({ title: 'Could not start', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <UModal
    :open="open"
    title="Test before saving"
    description="Run a test suite with the settings in the form. The agent isn't changed — chat, the widget, the API and schedules keep using what is saved."
    @close="emit('close')"
  >
    <template #body>
      <div
        class="space-y-4 text-sm"
        data-testid="test-draft"
      >
        <p
          v-if="!paid"
          class="text-muted"
        >
          Test suites are part of the Pro and Business plans.
        </p>
        <p
          v-else-if="isLoading"
          class="text-muted"
        >
          Loading test suites…
        </p>
        <div
          v-else-if="!suites.length"
          class="space-y-2"
        >
          <p class="text-muted">
            This agent has no test suite yet. Make one in the Evals tab (or add runs to one from their page), then test your changes here.
          </p>
          <UButton
            size="sm"
            variant="soft"
            icon="i-lucide-clipboard-check"
            @click="emit('suites')"
          >
            Go to Evals
          </UButton>
        </div>
        <template v-else>
          <UFormField label="Test suite">
            <USelect
              v-model="suiteId"
              :items="suites.map(s => ({ label: `${s.name} · ${s.cases.length} case${s.cases.length === 1 ? '' : 's'}`, value: s.id }))"
              value-key="value"
              class="w-full"
              data-testid="test-draft-suite"
            />
          </UFormField>
          <p
            v-if="problem"
            class="text-amber-700 dark:text-amber-300"
            data-testid="test-draft-problem"
          >
            {{ problem }}
          </p>
          <div
            v-else-if="estimate"
            class="rounded-lg border border-default p-3 space-y-1"
          >
            <p>
              Testing: <strong>{{ changed.join(', ') }}</strong>
            </p>
            <p class="text-muted">
              {{ estimate.cases }} case{{ estimate.cases === 1 ? '' : 's' }} on {{ estimate.model }} ·
              about <strong class="text-default">{{ estimate.estimated_credits }}</strong> credits{{ estimate.byok ? ' (your own key)' : '' }}.
              Compared with the agent as saved.
            </p>
            <p
              v-if="promptLinked && estimate.draft_fields?.includes('system_prompt')"
              class="text-amber-700 dark:text-amber-300"
            >
              This agent's instructions come from the Prompt Library; this test uses the system prompt in the form instead of them.
            </p>
          </div>
          <p
            v-else
            class="text-muted"
          >
            Working out the cost…
          </p>
        </template>
      </div>
    </template>
    <template #footer>
      <div class="flex justify-end gap-2 w-full">
        <UButton
          color="neutral"
          variant="outline"
          @click="emit('close')"
        >
          Cancel
        </UButton>
        <UButton
          icon="i-lucide-flask-conical"
          :disabled="!estimate || !!problem"
          :loading="startRun.isPending.value"
          data-testid="test-draft-run"
          @click="onRun"
        >
          Run test
        </UButton>
      </div>
    </template>
  </UModal>
</template>
