<script setup lang="ts">
import { useCreateEvalSuiteMutation, useUpdateEvalSuiteMutation } from '~/queries/useEvals'
import type { AssertionType, EvalCaseDef, EvalSuiteOut } from '~/types/eval'
import { casesFromFile } from '~/utils/evalCases'
import { getErrorMessage } from '~/utils/error'

// multiStep: an agent with steps is judged on its final answer only — no
// Deep Research cases, no checks of what one agent's run retrieved or cited.
// suite: edit it (its cases keep their ids); without it, a new suite.
const props = defineProps<{ open: boolean, agentId: string, multiStep?: boolean, suite?: EvalSuiteOut | null }>()
const emit = defineEmits<{ close: [], saved: [] }>()

const toast = useToast()
const createSuite = useCreateEvalSuiteMutation(() => props.agentId)
const updateSuite = useUpdateEvalSuiteMutation(() => props.agentId)
const editing = computed(() => !!props.suite)

const ASSERTION_TYPES: { value: AssertionType, label: string }[] = [
  { value: 'contains', label: 'Contains (whole words)' },
  { value: 'not_contains', label: 'Not contains (whole words)' },
  { value: 'contains_text', label: 'Contains text (any part)' },
  { value: 'not_contains_text', label: 'Not contains text (any part)' },
  { value: 'equals', label: 'Equals' },
  { value: 'regex', label: 'Regex' },
  { value: 'judge', label: 'LLM judge' },
  { value: 'retrieves_source', label: 'Retrieves source' },
  { value: 'cites_source', label: 'Cites source' },
  { value: 'faithfulness', label: 'Faithfulness (research)' }
]

const SOURCE_TYPES = new Set<AssertionType>(['retrieves_source', 'cites_source'])
const MAX_RESEARCH_CASES = 10 // backend: schemas/eval.py MAX_RESEARCH_CASES

// Deep Research cases: the output is a cited report; faithfulness checks its
// claims against what the cited sources said (a cheap LLM judge, not billed).
const caseModes = [
  { label: 'Agent run', value: 'agent' },
  { label: 'Deep research · Quick', value: 'quick' },
  { label: 'Deep research · Standard', value: 'standard-research' }
]
const researchCount = computed(() => cases.value.filter(c => c.research).length)

function caseMode(c: EvalCaseDef): string {
  if (!c.research) return 'agent'
  return c.research.depth === 'standard' ? 'standard-research' : 'quick'
}

function setCaseMode(c: EvalCaseDef, mode: string) {
  if (mode === 'agent') {
    c.research = null
    c.assertions = c.assertions.filter(a => a.type !== 'faithfulness')
    if (!c.assertions.length) c.assertions.push({ type: 'contains', value: '', criteria: '' })
    return
  }
  c.research = { depth: mode === 'standard-research' ? 'standard' : 'quick' }
  if (!c.assertions.some(a => a.type === 'faithfulness')) {
    c.assertions.push({ type: 'faithfulness', value: '0.8', criteria: '' })
  }
}

function assertionTypes(c: EvalCaseDef) {
  if (props.multiStep) return ASSERTION_TYPES.filter(t => t.value !== 'faithfulness' && !SOURCE_TYPES.has(t.value))
  return c.research ? ASSERTION_TYPES : ASSERTION_TYPES.filter(t => t.value !== 'faithfulness')
}

function blankCase(): EvalCaseDef {
  return { input: '', assertions: [{ type: 'contains', value: '', criteria: '' }] }
}

const name = ref('')
const description = ref('')
const autoRun = ref(false)
const cases = ref<EvalCaseDef[]>([blankCase()])

function reset() {
  name.value = ''
  description.value = ''
  autoRun.value = false
  cases.value = [blankCase()]
}

// Opening on a suite: its name, description and cases (a copy — nothing
// changes until Save).
watch(() => [props.open, props.suite] as const, ([open, suite]) => {
  if (!open) return
  if (suite) {
    name.value = suite.name
    description.value = suite.description ?? ''
    autoRun.value = !!suite.auto_run
    cases.value = suite.cases.map(c => ({
      ...c,
      research: c.research ?? null,
      assertions: c.assertions.map(a => ({ type: a.type, value: a.value ?? '', criteria: a.criteria ?? '' }))
    }))
  } else {
    reset()
  }
}, { immediate: true })

// Import: a JSON file of cases (as exported), or a CSV with an "input" column
// and optional "contains" / "judge" columns. Added after the cases there are.
const fileInput = ref<HTMLInputElement | null>(null)
async function onImport(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0]
  if (fileInput.value) fileInput.value.value = ''
  if (!file) return
  try {
    const imported = await casesFromFile(file)
    const room = 50 - cases.value.filter(c => c.input.trim()).length
    if (imported.length > room) throw new Error(`Only ${room} more cases fit (50 per suite)`)
    cases.value = [...cases.value.filter(c => c.input.trim()), ...imported]
    toast.add({ title: `${imported.length} case${imported.length === 1 ? '' : 's'} imported`, color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Could not import', description: getErrorMessage(err), color: 'error' })
  }
}

function addCase() {
  if (cases.value.length >= 50) return
  cases.value.push(blankCase())
}
function removeCase(i: number) {
  if (cases.value.length <= 1) return
  cases.value.splice(i, 1)
}
function addAssertion(c: EvalCaseDef) {
  if (c.assertions.length >= 10) return
  c.assertions.push({ type: 'contains', value: '', criteria: '' })
}
function removeAssertion(c: EvalCaseDef, i: number) {
  if (c.assertions.length <= 1) return
  c.assertions.splice(i, 1)
}

const canSubmit = computed(() =>
  name.value.trim().length > 0
  && cases.value.every(c =>
    c.input.trim().length > 0
    && c.assertions.every(a => a.type === 'judge' ? !!a.criteria?.trim() : !!a.value?.trim())
  )
  && researchCount.value <= MAX_RESEARCH_CASES
)

async function onSubmit() {
  if (!canSubmit.value) return
  try {
    const body = {
      name: name.value.trim(),
      description: description.value.trim() || null,
      auto_run: autoRun.value,
      cases: cases.value.map(c => ({
        ...(c.id ? { id: c.id } : {}),
        input: c.input.trim(),
        research: c.research ?? null,
        assertions: c.assertions.map(a => ({
          type: a.type,
          ...(a.type === 'judge' ? { criteria: a.criteria } : { value: a.value })
        }))
      }))
    }
    if (props.suite) await updateSuite.mutateAsync({ suiteId: props.suite.id, body })
    else await createSuite.mutateAsync(body)
    toast.add({ title: props.suite ? 'Eval suite saved' : 'Eval suite created', color: 'success' })
    reset()
    emit('saved')
    emit('close')
  } catch (err: unknown) {
    toast.add({ title: props.suite ? 'Failed to save' : 'Failed to create', description: getErrorMessage(err), color: 'error' })
  }
}
</script>

<template>
  <UModal
    :open="open"
    :ui="{ content: 'max-w-2xl' }"
    @close="emit('close')"
  >
    <template #header>
      <h3 class="text-base font-semibold">
        {{ editing ? 'Edit Eval Suite' : 'New Eval Suite' }}
      </h3>
    </template>

    <template #body>
      <div class="space-y-4">
        <UFormField label="Name">
          <UInput
            v-model="name"
            placeholder="e.g. Math accuracy"
            class="w-full"
          />
        </UFormField>
        <UCheckbox
          v-model="autoRun"
          label="Run after every change to the agent"
          description="A minute after the agent is saved (several saves in a row make one run). You're notified when a case that passed before fails. Each run costs credits like any eval."
          data-testid="eval-auto-run"
        />
        <UFormField label="Description (optional)">
          <UInput
            v-model="description"
            placeholder="What this suite checks"
            class="w-full"
          />
        </UFormField>

        <div class="space-y-3">
          <div class="flex items-center justify-between">
            <span class="text-sm font-medium">Test cases ({{ cases.length }})</span>
            <input
              ref="fileInput"
              type="file"
              accept=".json,.csv,application/json,text/csv"
              class="hidden"
              data-testid="eval-import-file"
              @change="onImport"
            >
            <UButton
              icon="i-lucide-upload"
              size="xs"
              color="neutral"
              variant="ghost"
              class="ml-auto"
              @click="fileInput?.click()"
            >
              Import
            </UButton>
            <UButton
              icon="i-lucide-plus"
              size="xs"
              variant="soft"
              :disabled="cases.length >= 50"
              @click="addCase"
            >
              Add case
            </UButton>
          </div>
          <p
            v-if="researchCount"
            class="text-xs"
            :class="researchCount > MAX_RESEARCH_CASES ? 'text-error' : 'text-muted'"
          >
            {{ researchCount }}/{{ MAX_RESEARCH_CASES }} Deep Research cases — each takes minutes and uses research credits.
          </p>

          <div
            v-for="(c, ci) in cases"
            :key="ci"
            class="rounded-lg border border-default p-3 space-y-2"
          >
            <div class="flex items-center justify-between">
              <span class="text-xs font-semibold text-muted">Case {{ ci + 1 }}</span>
              <UButton
                icon="i-lucide-trash-2"
                size="xs"
                variant="ghost"
                color="error"
                :disabled="cases.length <= 1"
                @click="removeCase(ci)"
              />
            </div>
            <UTextarea
              v-model="c.input"
              :placeholder="c.research ? 'Research question' : 'Input / task for the agent'"
              :rows="2"
              class="w-full text-sm"
            />
            <USelect
              v-if="!multiStep"
              :model-value="caseMode(c)"
              :items="caseModes"
              value-key="value"
              size="sm"
              class="w-60"
              aria-label="Case mode"
              @update:model-value="setCaseMode(c, $event as string)"
            />

            <div
              v-for="(a, ai) in c.assertions"
              :key="ai"
              class="flex items-start gap-2"
            >
              <USelect
                v-model="a.type"
                :items="assertionTypes(c)"
                value-key="value"
                size="sm"
                class="w-36 shrink-0"
              />
              <UInput
                v-if="a.type === 'judge'"
                v-model="a.criteria"
                placeholder="Judge criteria (rubric)"
                size="sm"
                class="flex-1"
              />
              <UInput
                v-else
                v-model="a.value"
                :placeholder="a.type === 'faithfulness' ? 'Minimum score 0–1, e.g. 0.8' : SOURCE_TYPES.has(a.type) ? 'Document name or section, e.g. refund-policy.md' : 'Expected value / pattern'"
                size="sm"
                class="flex-1"
              />
              <UButton
                icon="i-lucide-x"
                size="xs"
                variant="ghost"
                color="neutral"
                :disabled="c.assertions.length <= 1"
                @click="removeAssertion(c, ai)"
              />
            </div>
            <UButton
              icon="i-lucide-plus"
              size="xs"
              variant="link"
              :disabled="c.assertions.length >= 10"
              @click="addAssertion(c)"
            >
              Add assertion
            </UButton>
          </div>
        </div>
      </div>
    </template>

    <template #footer>
      <div class="flex justify-end gap-2">
        <UButton
          color="neutral"
          variant="outline"
          @click="emit('close')"
        >
          Cancel
        </UButton>
        <UButton
          :loading="createSuite.isPending.value || updateSuite.isPending.value"
          :disabled="!canSubmit"
          @click="onSubmit"
        >
          {{ editing ? 'Save' : 'Create suite' }}
        </UButton>
      </div>
    </template>
  </UModal>
</template>
