<script setup lang="ts">
import Papa from 'papaparse'
import type { BatchRunCreate, BatchRunEstimate } from '~/types/batch-run'
import { BATCH_DEFAULT_CONCURRENCY, BATCH_LIMITS, BATCH_MAX_CONCURRENCY, TOOLS_ACTING_OUTSIDE } from '~/utils/constants'
import { useUserQuery } from '~/queries/useUser'
import { useEstimateBatchMutation } from '~/queries/useBatchRuns'

// A batch is either a list (one task per line) or a table: a file with a
// header row, and one template that every row fills in. The file is read
// here, in the browser; the server only ever gets rows.
const props = defineProps<{
  agentId: string
  loading: boolean
  /** The agent's tools, to say so when it can act outside the app for every task. */
  agentTools?: string[]
}>()

const emit = defineEmits<{
  submit: [payload: BatchRunCreate, count: number]
}>()

const mode = ref<'list' | 'table'>('list')
const modes = [
  { label: 'List', value: 'list', icon: 'i-lucide-list' },
  { label: 'Table + template', value: 'table', icon: 'i-lucide-table' }
]

const concurrency = ref(BATCH_DEFAULT_CONCURRENCY)
const { data: userData } = useUserQuery()
// (The server decides; this mirrors it.)
const maxConcurrency = computed(() => BATCH_MAX_CONCURRENCY[userData.value?.data?.tier ?? ''] ?? BATCH_DEFAULT_CONCURRENCY)

// ── List ──
const listText = ref('')
const debouncedList = refDebounced(listText, 300)
const listTasks = computed(() => debouncedList.value.split('\n').map(l => l.trim()).filter(Boolean))

// ── Table ──
const fileInput = ref<HTMLInputElement>()
const fileName = ref('')
const fileError = ref('')
const columns = ref<string[]>([])
const rows = shallowRef<string[][]>([])
const template = ref('')
const seeded = ref('')
const templateBox = ref<{ textareaRef?: HTMLTextAreaElement }>()

const COLUMN_NAME = /^[\p{L}\p{N}_ ]+$/u
const PLACEHOLDER = /\{\{\s*([\p{L}\p{N}_ ]+?)\s*\}\}/gu

function resetTable() {
  fileName.value = ''
  columns.value = []
  rows.value = []
}

function onFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  fileError.value = ''
  resetTable()
  if (file.size > BATCH_LIMITS.fileBytes) {
    fileError.value = `That file is ${(file.size / 1024 / 1024).toFixed(1)} MB; the most is ${BATCH_LIMITS.fileBytes / 1024 / 1024} MB.`
    return
  }
  Papa.parse<string[]>(file, {
    skipEmptyLines: 'greedy',
    complete: (parsed) => {
      const [head, ...body] = parsed.data
      const names = (head ?? []).map(name => String(name ?? '').trim())
      const problem = tableProblem(names, body)
      if (problem) {
        fileError.value = problem
        return
      }
      fileName.value = file.name
      columns.value = names
      // Short rows are padded: a trailing empty cell is often left out of a file.
      rows.value = body.map(row => names.map((_, i) => String(row[i] ?? '')))
      // Start the template off with the first column — also when what is there
      // is only the start-off of the file chosen before, never the user's own text.
      if (!template.value.trim() || template.value === seeded.value) {
        seeded.value = tag(names[0]!)
        template.value = seeded.value
      }
    },
    error: () => {
      fileError.value = 'That file could not be read as a table.'
    }
  })
}

function tableProblem(names: string[], body: string[][]): string {
  if (!names.length || !body.length) return 'The file needs a header row and at least one row under it.'
  if (names.length > BATCH_LIMITS.columns) return `The file has ${names.length} columns; the most is ${BATCH_LIMITS.columns}.`
  if (body.length > BATCH_LIMITS.rows) return `The file has ${body.length} rows; the most is ${BATCH_LIMITS.rows}.`
  const bad = names.find(name => !name || name.length > BATCH_LIMITS.columnName || !COLUMN_NAME.test(name))
  if (bad !== undefined) return `Column name “${bad.slice(0, 40)}” can't be used: letters, digits, spaces and underscores only.`
  if (new Set(names).size !== names.length) return 'Two columns have the same name.'
  const wide = body.findIndex(row => row.length > names.length)
  if (wide !== -1) return `Row ${wide + 1} has more values than there are columns.`
  const long = body.findIndex(row => row.some(cell => String(cell ?? '').length > BATCH_LIMITS.cell))
  if (long !== -1) return `Row ${long + 1} has a value longer than ${BATCH_LIMITS.cell} characters.`
  return ''
}

function tag(name: string): string {
  return `{{${name}}}`
}

function insertColumn(name: string) {
  const box = templateBox.value?.textareaRef
  const at = box ? box.selectionStart : template.value.length
  template.value = template.value.slice(0, at) + tag(name) + template.value.slice(at)
}

// The same filling-in the server does — one pass, so a value is never read as a placeholder.
function fill(row: string[]): string {
  return template.value.replace(PLACEHOLDER, (whole, name: string) => {
    const index = columns.value.indexOf(name.trim())
    return index === -1 ? whole : row[index] ?? ''
  }).trim()
}

const templateProblem = computed(() => {
  if (!columns.value.length) return ''
  const used = [...template.value.matchAll(PLACEHOLDER)].map(m => m[1]!.trim())
  if (!used.length) return 'The template uses no column — click a column to put it in.'
  const unknown = used.find(name => !columns.value.includes(name))
  if (unknown) return `${tag(unknown)} is not a column of the file.`
  const long = rows.value.findIndex(row => fill(row).length > BATCH_LIMITS.task)
  if (long !== -1) return `Row ${long + 1} makes a task longer than ${BATCH_LIMITS.task} characters.`
  const empty = rows.value.findIndex(row => !fill(row))
  if (empty !== -1) return `Row ${empty + 1} makes an empty task.`
  return ''
})
const preview = computed(() => templateProblem.value ? [] : rows.value.slice(0, 3).map(fill))

// ── What is about to run ──
const count = computed(() => mode.value === 'list' ? listTasks.value.length : rows.value.length)
const problem = computed(() => {
  if (mode.value === 'list') {
    return count.value > BATCH_LIMITS.rows ? `That is ${count.value} tasks; the most is ${BATCH_LIMITS.rows}.` : ''
  }
  return templateProblem.value
})
const ready = computed(() => count.value > 0 && !problem.value
  && concurrency.value >= 1 && concurrency.value <= maxConcurrency.value)

const estimateMutation = useEstimateBatchMutation(() => props.agentId)
const estimate = ref<BatchRunEstimate | null>(null)
watchDebounced(count, async (n) => {
  estimate.value = null
  if (!n || n > BATCH_LIMITS.rows) return
  try {
    const res = await estimateMutation.mutateAsync(n)
    if (count.value === n) estimate.value = res.data
  } catch { /* no estimate; starting the batch still checks the credits */ }
}, { debounce: 400, immediate: true })

const actsOutside = computed(() => (props.agentTools ?? []).some(tool => TOOLS_ACTING_OUTSIDE.has(tool)))
const confirming = ref(false)

function payload(): BatchRunCreate {
  return mode.value === 'list'
    ? { tasks: listTasks.value, concurrency: concurrency.value }
    : { template: template.value, columns: columns.value, rows: rows.value, concurrency: concurrency.value }
}

function onStart() {
  if (!ready.value) return
  if (actsOutside.value) {
    confirming.value = true
    return
  }
  emit('submit', payload(), count.value)
}

function onConfirmed() {
  confirming.value = false
  emit('submit', payload(), count.value)
}
</script>

<template>
  <div
    class="rounded-xl border border-default bg-default p-5 sm:p-6 space-y-4"
    data-testid="batch-input"
  >
    <div class="flex items-start justify-between gap-3 flex-wrap">
      <div class="flex items-center gap-3">
        <div class="flex items-center justify-center size-10 rounded-xl bg-amber-100 dark:bg-amber-900/30">
          <UIcon
            name="i-lucide-layers"
            class="size-5 text-amber-600 dark:text-amber-400"
          />
        </div>
        <div>
          <p class="text-sm font-semibold">
            New batch
          </p>
          <p class="text-xs text-muted mt-0.5">
            Run this agent once per task — up to {{ BATCH_LIMITS.rows }} at a time.
          </p>
        </div>
      </div>
      <UTabs
        v-model="mode"
        :items="modes"
        :content="false"
        size="xs"
        aria-label="How the inputs are given"
        :ui="{ trigger: 'data-[state=inactive]:text-toned' }"
        data-testid="batch-mode"
      />
    </div>

    <!-- List: one task per line -->
    <div v-if="mode === 'list'">
      <UTextarea
        v-model="listText"
        placeholder="Summarize this article about AI safety&#10;Write a product description for wireless headphones&#10;Translate this paragraph to Spanish"
        :rows="8"
        class="w-full font-mono text-xs"
        aria-label="Tasks, one per line"
      />
      <p class="text-xs text-muted mt-1">
        One task per line.
      </p>
    </div>

    <!-- Table: a file with a header row, and one template for every row -->
    <div
      v-else
      class="space-y-3"
    >
      <div class="flex items-center gap-2 flex-wrap">
        <UButton
          type="button"
          size="xs"
          icon="i-lucide-upload"
          variant="outline"
          color="neutral"
          @click="fileInput?.click()"
        >
          {{ fileName ? 'Choose another file' : 'Choose a CSV file' }}
        </UButton>
        <span
          v-if="fileName"
          class="text-xs text-muted inline-flex items-center gap-1"
        >
          <UIcon
            name="i-lucide-file-spreadsheet"
            class="size-3.5"
          />
          {{ fileName }} · {{ rows.length }} rows · {{ columns.length }} columns
        </span>
        <input
          ref="fileInput"
          type="file"
          accept=".csv,.tsv,.txt"
          class="hidden"
          data-testid="batch-file"
          @change="onFile"
        >
      </div>
      <p
        v-if="!fileName && !fileError"
        class="text-xs text-muted"
      >
        The first row names the columns. The file is read here in your browser; only its rows are sent.
      </p>
      <p
        v-if="fileError"
        class="text-xs text-error"
      >
        {{ fileError }}
      </p>

      <template v-if="columns.length">
        <div>
          <p class="text-xs font-medium text-muted mb-1.5">
            Columns — click one to put it in the template
          </p>
          <div class="flex flex-wrap gap-1.5">
            <UButton
              v-for="name in columns"
              :key="name"
              type="button"
              size="xs"
              color="neutral"
              variant="soft"
              class="font-mono"
              @click="insertColumn(name)"
            >
              {{ tag(name) }}
            </UButton>
          </div>
        </div>

        <div>
          <label
            class="text-xs font-medium text-muted mb-1.5 block"
            for="batch-template"
          >Task for every row</label>
          <UTextarea
            id="batch-template"
            ref="templateBox"
            v-model="template"
            :rows="3"
            class="w-full text-sm"
            placeholder="Write a product description for {{name}}, priced at {{price}}."
          />
        </div>

        <div
          v-if="preview.length"
          class="rounded-lg border border-default bg-elevated/40 p-3 space-y-2"
          data-testid="batch-preview"
        >
          <p class="text-xs font-medium text-muted">
            The first {{ preview.length }} of {{ rows.length }} tasks
          </p>
          <p
            v-for="(task, index) in preview"
            :key="index"
            class="text-xs whitespace-pre-wrap break-words line-clamp-3"
          >
            <span class="text-muted tabular-nums">{{ index + 1 }}.</span> {{ task }}
          </p>
        </div>
      </template>
    </div>

    <p
      v-if="problem"
      class="text-xs text-error"
      data-testid="batch-problem"
    >
      {{ problem }}
    </p>

    <div class="flex items-end justify-between gap-4 flex-wrap">
      <UFormField
        label="Tasks at once"
        :help="`Up to ${maxConcurrency} on your plan`"
      >
        <UInput
          v-model.number="concurrency"
          type="number"
          :min="1"
          :max="maxConcurrency"
          class="w-20"
          aria-label="Tasks at once"
        />
      </UFormField>

      <div class="text-right">
        <p
          class="text-xs text-muted tabular-nums"
          data-testid="batch-estimate"
        >
          {{ count }} task{{ count !== 1 ? 's' : '' }}
          <template v-if="estimate && count">
            ·
            <template v-if="estimate.has_byok">
              your own API key (no credits)
            </template>
            <template v-else>
              ≈ {{ estimate.total_credits }} credits ({{ estimate.total_tasks }} × {{ estimate.credit_cost_per_task }})
            </template>
          </template>
        </p>
        <UButton
          type="button"
          class="mt-2"
          icon="i-lucide-play"
          size="sm"
          :loading="loading"
          :disabled="!ready"
          @click="onStart"
        >
          Start Batch
        </UButton>
      </div>
    </div>

    <CommonConfirmModal
      :open="confirming"
      title="This agent can act outside the app"
      :description="`It has tools that send or change things elsewhere (an email, a request, a file, a commit…), and it will run ${count} times — once per task, with nobody checking each one. Rows from a source you don't control can also carry instructions to the agent.`"
      confirm-label="Start anyway"
      @close="confirming = false"
      @confirm="onConfirmed"
    />
  </div>
</template>
