<script setup lang="ts">
import { useCreateEvalSuiteMutation } from '~/queries/useEvals'
import type { AssertionType, EvalCaseDef } from '~/types/eval'
import { getErrorMessage } from '~/utils/error'

const props = defineProps<{ open: boolean, agentId: string }>()
const emit = defineEmits<{ close: [], saved: [] }>()

const toast = useToast()
const createSuite = useCreateEvalSuiteMutation(() => props.agentId)

const ASSERTION_TYPES: { value: AssertionType, label: string }[] = [
  { value: 'contains', label: 'Contains' },
  { value: 'not_contains', label: 'Not contains' },
  { value: 'equals', label: 'Equals' },
  { value: 'regex', label: 'Regex' },
  { value: 'judge', label: 'LLM judge' },
  { value: 'retrieves_source', label: 'Retrieves source' },
  { value: 'cites_source', label: 'Cites source' }
]

const SOURCE_TYPES = new Set<AssertionType>(['retrieves_source', 'cites_source'])

function blankCase(): EvalCaseDef {
  return { input: '', assertions: [{ type: 'contains', value: '', criteria: '' }] }
}

const name = ref('')
const description = ref('')
const cases = ref<EvalCaseDef[]>([blankCase()])

function reset() {
  name.value = ''
  description.value = ''
  cases.value = [blankCase()]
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
)

async function onSubmit() {
  if (!canSubmit.value) return
  try {
    await createSuite.mutateAsync({
      name: name.value.trim(),
      description: description.value.trim() || null,
      cases: cases.value.map(c => ({
        input: c.input.trim(),
        assertions: c.assertions.map(a => ({
          type: a.type,
          ...(a.type === 'judge' ? { criteria: a.criteria } : { value: a.value })
        }))
      }))
    })
    toast.add({ title: 'Eval suite created', color: 'success' })
    reset()
    emit('saved')
    emit('close')
  } catch (err: unknown) {
    toast.add({ title: 'Failed to create', description: getErrorMessage(err), color: 'error' })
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
        New Eval Suite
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
              placeholder="Input / task for the agent"
              :rows="2"
              class="w-full text-sm"
            />

            <div
              v-for="(a, ai) in c.assertions"
              :key="ai"
              class="flex items-start gap-2"
            >
              <USelect
                v-model="a.type"
                :items="ASSERTION_TYPES"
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
                :placeholder="SOURCE_TYPES.has(a.type) ? 'Document name or section, e.g. refund-policy.md' : 'Expected value / pattern'"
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
          :loading="createSuite.isPending.value"
          :disabled="!canSubmit"
          @click="onSubmit"
        >
          Create suite
        </UButton>
      </div>
    </template>
  </UModal>
</template>
