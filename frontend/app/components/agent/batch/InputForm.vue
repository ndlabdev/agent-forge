<script setup lang="ts">
import Papa from 'papaparse'
import type { BatchRunCreate, BatchRunEstimate } from '~/types/batch-run'
import type { RunOut } from '~/types/run'
import { BATCH_DEFAULT_CONCURRENCY, BATCH_LIMITS, BATCH_MAX_CONCURRENCY, TOOLS_ACTING_OUTSIDE } from '~/utils/constants'
import { useUserQuery } from '~/queries/useUser'
import { useEstimateBatchMutation } from '~/queries/useBatchRuns'
import { useStartRunMutation } from '~/queries/useRuns'
import { getErrorMessage } from '~/utils/error'
import { blankCell, nothingFound, rowsToTry } from '~/utils/listRows'

// Run on a list (direction B1 + "try the first row"): ① your list — a
// spreadsheet, or lines pasted in (a table of one column, "input") ② what to
// do with each row — a template its columns fill in ③ what you get back — your
// table with the agent's answer in new columns. The file is read here, in the
// browser; the server only ever gets rows.
const props = defineProps<{
  agentId: string
  loading: boolean
  /** The agent's tools, to say so when it can act outside the app for every row. */
  agentTools?: string[]
  /** Its output schema's top-level fields: each becomes a column of the result. */
  outputFields?: string[]
}>()

const emit = defineEmits<{
  submit: [payload: BatchRunCreate, count: number]
}>()

const source = ref<'file' | 'paste'>('file')
const PASTED = 'input'

const concurrency = ref(BATCH_DEFAULT_CONCURRENCY)
const { data: userData } = useUserQuery()
// (The server decides; this mirrors it.)
const maxConcurrency = computed(() => BATCH_MAX_CONCURRENCY[userData.value?.data?.tier ?? ''] ?? BATCH_DEFAULT_CONCURRENCY)

// ── ① The list ──
const listText = ref('')
const debouncedList = refDebounced(listText, 300)
const pastedRows = computed(() => debouncedList.value.split('\n').map(l => l.trim()).filter(Boolean).map(l => [l]))

const fileInput = ref<HTMLInputElement>()
const fileName = ref('')
const fileError = ref('')
const fileColumns = ref<string[]>([])
const fileRows = shallowRef<string[][]>([])

const columns = computed(() => source.value === 'file' ? fileColumns.value : [PASTED])
const rows = computed(() => source.value === 'file' ? fileRows.value : pastedRows.value)

const COLUMN_NAME = /^[\p{L}\p{N}_ ]+$/u
const PLACEHOLDER = /\{\{\s*([\p{L}\p{N}_ ]+?)\s*\}\}/gu

function onFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  fileError.value = ''
  fileName.value = ''
  fileColumns.value = []
  fileRows.value = []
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
      fileColumns.value = names
      // Short rows are padded: a trailing empty cell is often left out of a file.
      fileRows.value = body.map(row => names.map((_, i) => String(row[i] ?? '')))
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

// ── ② What to do with each row ──
const template = ref('')
const seeded = ref('')
const templateBox = ref<{ textareaRef?: HTMLTextAreaElement }>()

function tag(name: string): string {
  return `{{${name}}}`
}

/** The column most likely to be what the agent reads: the one with the most text. */
function richestColumn(): string {
  const sample = rows.value.slice(0, 20)
  let best = 0
  let most = -1
  columns.value.forEach((_, i) => {
    const length = sample.reduce((sum, row) => sum + (row[i]?.length ?? 0), 0)
    if (length > most) {
      most = length
      best = i
    }
  })
  return columns.value[best] ?? PASTED
}

// Start the template off with that column — and again when the list changes,
// as long as what is there is only that start-off, never the user's own text.
watch([columns, () => rows.value.length > 0], () => {
  if (!columns.value.length || !rows.value.length) return
  if (!template.value.trim() || template.value === seeded.value) {
    seeded.value = tag(richestColumn())
    template.value = seeded.value
  }
})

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

const usedColumns = computed(() => [...new Set([...template.value.matchAll(PLACEHOLDER)].map(m => m[1]!.trim()))])

// A row whose every column the task uses is empty (or "-", "n/a"…) gives the
// agent nothing to work on: it is left out, and the form says which.
const skipped = computed(() => {
  const at = usedColumns.value.map(name => columns.value.indexOf(name))
  if (!at.length || at.includes(-1)) return []
  return rows.value.flatMap((row, i) => at.every(c => blankCell(row[c])) ? [i] : [])
})
// Where each row that runs sits in the file (rows left out are skipped).
const runIndexes = computed(() => {
  const out = new Set(skipped.value)
  return rows.value.flatMap((_, i) => out.has(i) ? [] : [i])
})
const runRows = computed(() => skipped.value.length ? runIndexes.value.map(i => rows.value[i]!) : rows.value)
const skippedNote = computed(() => {
  const n = skipped.value.length
  if (!n) return ''
  const shown = skipped.value.slice(0, 8).map(i => i + 1).join(', ')
  const which = usedColumns.value.map(tag).join(' / ')
  return `${n} row${n === 1 ? '' : 's'} will be skipped — ${which} is empty: row${n === 1 ? '' : 's'} ${shown}${n > 8 ? ` and ${n - 8} more` : ''}. They stay in your table, marked “skipped”.`
})

const templateProblem = computed(() => {
  if (!rows.value.length) return ''
  if (!usedColumns.value.length) return 'The task uses no column — click a column to put it in.'
  const unknown = usedColumns.value.find(name => !columns.value.includes(name))
  if (unknown) return `${tag(unknown)} is not a column of your list.`
  if (!runRows.value.length) return 'Every row is empty in the columns the task uses.'
  const long = runRows.value.findIndex(row => fill(row).length > BATCH_LIMITS.task)
  if (long !== -1) return `A row makes a task longer than ${BATCH_LIMITS.task} characters: “${fill(runRows.value[long]!).slice(0, 60)}…”`
  return ''
})

// ── ③ What you get back ──
const resultColumns = computed(() => props.outputFields?.length ? props.outputFields : ['answer'])
const previewRows = computed(() => runRows.value.slice(0, 3))
const firstTask = computed(() => runRows.value.length && !templateProblem.value ? fill(runRows.value[0]!) : '')

// ── Try a few rows first: the first and two picked at random — ordinary
// runs, their answers shown here (a row unlike the others is often mid-file).
const { api } = useApi()
const startRun = useStartRunMutation(() => props.agentId)
interface Trial { row: number, task: string, run: RunOut | null, error: string }
const trials = ref<Trial[]>([])
const trialKey = ref('')
let trialToken = 0
const ACTIVE = ['pending', 'running']
const trying = computed(() => trials.value.some(t => !t.error && (!t.run || ACTIVE.includes(t.run.status))))
const trialCount = computed(() => Math.min(3, runRows.value.length))

async function tryOne(token: number, at: number): Promise<void> {
  const update = (patch: Partial<Trial>) => {
    if (token !== trialToken) return
    trials.value = trials.value.map((t, i) => i === at ? { ...t, ...patch } : t)
  }
  try {
    let run = (await startRun.mutateAsync({ task: trials.value[at]!.task })).data
    // Bounded: a run ends within its own time limit (2 minutes) — look for 2.5.
    for (let i = 0; i < 75 && ACTIVE.includes(run.status); i++) {
      update({ run })
      await new Promise(resolve => setTimeout(resolve, 2000))
      if (token !== trialToken) return
      run = (await api<{ data: RunOut }>(`/runs/${run.id}`)).data
    }
    update({ run })
  } catch (err) {
    update({ error: getErrorMessage(err) })
  }
}

async function tryRows() {
  if (!firstTask.value) return
  const token = ++trialToken
  trialKey.value = `${template.value}|${runRows.value.length}`
  // (row: its number in the file, as the table and the CSV count them)
  trials.value = rowsToTry(runRows.value.length).map(i => ({ row: runIndexes.value[i]!, task: fill(runRows.value[i]!), run: null, error: '' }))
  await Promise.all(trials.value.map((_, at) => tryOne(token, at)))
}

// A changed list or task makes the tries out of date.
watch([template, runRows], () => {
  if (trials.value.length && trialKey.value !== `${template.value}|${runRows.value.length}`) {
    trialToken++
    trials.value = []
  }
})

function fieldsOf(run: RunOut | null): [string, string][] | null {
  const output = run?.output
  return output && typeof output === 'object' && !Array.isArray(output)
    ? Object.entries(output as Record<string, unknown>).map(([k, v]) => [k, v === null || v === undefined || v === '' ? '—' : typeof v === 'string' ? v : JSON.stringify(v)])
    : null
}
const trialLine = computed(() => {
  const { done, empty, failed } = trialSummary.value
  const n = trials.value.length
  const parts = [`${done - empty} answered`]
  if (empty) parts.push(`${empty} with nothing found`)
  if (failed) parts.push(`${failed} didn't finish`)
  return `Tried ${n} row${n === 1 ? '' : 's'}: ${parts.join(', ')}`
})
const trialSummary = computed(() => {
  const done = trials.value.filter(t => t.run?.status === 'success')
  const empty = done.filter(t => nothingFound(t.run!.result, t.run!.output)).length
  return { done: done.length, empty, failed: trials.value.filter(t => t.error || (t.run && !ACTIVE.includes(t.run.status) && t.run.status !== 'success')).length }
})

// ── Running it ──
const count = computed(() => runRows.value.length)
const problem = computed(() => {
  if (source.value === 'paste' && count.value > BATCH_LIMITS.rows) return `That is ${count.value} lines; the most is ${BATCH_LIMITS.rows}.`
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
  } catch { /* no estimate; starting still checks the credits */ }
}, { debounce: 400, immediate: true })

// Once a few rows were tried, priced from what they really cost.
const measured = computed(() => {
  const e = estimate.value
  const costs = trials.value.filter(t => t.run?.status === 'success').map(t => t.run!.total_cost ?? 0)
  if (!e || e.has_byok || e.row_credits === null || !costs.length || trying.value) return null
  const average = costs.reduce((a, b) => a + b, 0) / costs.length
  return Math.max(1, Math.ceil(Number((count.value * (e.row_credits + average / e.credit_value_usd)).toFixed(4))))
})

const actsOutside = computed(() => (props.agentTools ?? []).some(tool => TOOLS_ACTING_OUTSIDE.has(tool)))
// Trying a few rows runs them for real too: an agent that acts outside asks first.
const confirming = ref<'run' | 'try' | null>(null)
const confirmCount = computed(() => confirming.value === 'try' ? trialCount.value : count.value)

function payload(): BatchRunCreate {
  // Every row: the server leaves out the empty ones the same way (kept as
  // "skipped", so the table you get back lines up with yours).
  return { template: template.value, columns: columns.value, rows: rows.value, concurrency: concurrency.value }
}

function onStart() {
  if (!ready.value) return
  if (actsOutside.value) {
    confirming.value = 'run'
    return
  }
  emit('submit', payload(), count.value)
}

function onTry() {
  if (actsOutside.value) confirming.value = 'try'
  else tryRows()
}

function onConfirmed() {
  const what = confirming.value
  confirming.value = null
  if (what === 'try') tryRows()
  else emit('submit', payload(), count.value)
}

// For the picture shown before the first list (batch/Intro.vue).
defineExpose({
  chooseFile() {
    source.value = 'file'
    nextTick(() => fileInput.value?.click())
  },
  paste(lines: string[] = []) {
    source.value = 'paste'
    listText.value = lines.join('\n')
  }
})
</script>

<template>
  <div
    class="grid grid-cols-[minmax(0,1fr)] gap-4 lg:grid-cols-[minmax(0,1fr)_17rem] lg:items-start"
    data-testid="batch-input"
  >
    <div class="min-w-0 rounded-xl border border-default bg-default p-4 sm:p-6 space-y-6">
      <!-- ① Your list -->
      <section class="flex gap-3">
        <span class="step-num">1</span>
        <div class="min-w-0 flex-1 space-y-2">
          <div class="flex items-center justify-between gap-3 flex-wrap">
            <h3 class="text-sm font-semibold">
              Your list
            </h3>
            <UButton
              size="xs"
              variant="link"
              data-testid="batch-source"
              @click="source = source === 'file' ? 'paste' : 'file'"
            >
              {{ source === 'file' ? 'or paste it, one per line' : 'or upload a spreadsheet' }}
            </UButton>
          </div>

          <template v-if="source === 'file'">
            <div class="flex items-center gap-2 flex-wrap">
              <UButton
                type="button"
                size="sm"
                icon="i-lucide-upload"
                :variant="fileName ? 'outline' : 'solid'"
                :color="fileName ? 'neutral' : 'primary'"
                @click="fileInput?.click()"
              >
                {{ fileName ? 'Choose another file' : 'Upload a spreadsheet (CSV)' }}
              </UButton>
              <span
                v-if="fileName"
                class="text-xs text-muted inline-flex items-center gap-1 flex-wrap"
              >
                <UIcon
                  name="i-lucide-file-spreadsheet"
                  class="size-3.5"
                />
                {{ fileName }} · {{ rows.length }} row{{ rows.length === 1 ? '' : 's' }} · columns
                <span
                  v-for="name in columns"
                  :key="name"
                  class="font-mono rounded bg-elevated px-1"
                >{{ name }}</span>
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
              One row per item; the first row names the columns. Export it from Excel or Google Sheets as CSV. It's read here in your browser — only its rows are sent.
            </p>
            <p
              v-if="fileError"
              class="text-xs text-error"
            >
              {{ fileError }}
            </p>
          </template>
          <template v-else>
            <UTextarea
              v-model="listText"
              :rows="6"
              class="w-full text-sm"
              placeholder="One item per line — each becomes one run of the agent"
              aria-label="Your list, one item per line"
              data-testid="batch-paste"
            />
          </template>
        </div>
      </section>

      <!-- ② What to do with each row -->
      <section
        class="flex gap-3"
        :class="!rows.length && 'opacity-50'"
      >
        <span class="step-num">2</span>
        <div class="min-w-0 flex-1 space-y-2">
          <h3 class="text-sm font-semibold">
            What to do with each row
          </h3>
          <UTextarea
            id="batch-template"
            ref="templateBox"
            v-model="template"
            :rows="2"
            :disabled="!rows.length"
            class="w-full text-sm"
            placeholder="Extract the contact from: {{signature}}"
            aria-label="What to do with each row"
          />
          <div
            v-if="rows.length"
            class="flex items-center gap-1.5 flex-wrap text-xs text-muted"
          >
            <span>Click a column to put it in:</span>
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
          <p
            v-if="skippedNote"
            class="text-xs text-warning"
            data-testid="batch-skipped"
          >
            {{ skippedNote }}
          </p>
          <p
            v-if="firstTask"
            class="text-xs text-muted break-words"
            data-testid="batch-first-task"
          >
            Row 1 becomes: <span class="text-default">“{{ firstTask.length > 220 ? firstTask.slice(0, 220) + '…' : firstTask }}”</span>
          </p>
        </div>
      </section>

      <!-- ③ What you get back -->
      <section
        class="flex gap-3"
        :class="!rows.length && 'opacity-50'"
      >
        <span class="step-num">3</span>
        <div class="min-w-0 flex-1 space-y-2">
          <h3 class="text-sm font-semibold">
            What you get back
            <span class="font-normal text-xs text-muted">— your table, with the agent's answer in new columns</span>
          </h3>
          <div
            v-if="rows.length"
            class="overflow-x-auto rounded-lg border border-default"
            data-testid="batch-preview"
          >
            <table class="w-full min-w-[32rem] text-xs">
              <thead>
                <tr class="text-left text-muted">
                  <th
                    v-for="name in columns"
                    :key="`c-${name}`"
                    class="px-3 py-2 font-medium"
                  >
                    {{ name }}
                  </th>
                  <th
                    v-for="name in resultColumns"
                    :key="`r-${name}`"
                    class="px-3 py-2 font-medium bg-success/10 text-success"
                  >
                    {{ name }}
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="(row, r) in previewRows"
                  :key="r"
                  class="border-t border-default align-top"
                >
                  <td
                    v-for="(cell, c) in row"
                    :key="c"
                    class="px-3 py-2 max-w-64"
                  >
                    <span class="line-clamp-2 break-words">{{ cell }}</span>
                  </td>
                  <td
                    v-for="name in resultColumns"
                    :key="name"
                    class="px-3 py-2 bg-success/5 text-dimmed italic whitespace-nowrap"
                  >
                    {{ r === 0 ? 'filled in' : '…' }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <p
            v-else
            class="text-xs text-muted"
          >
            Each row comes back with {{ resultColumns.length === 1 ? 'a new column' : 'new columns' }}:
            <span
              v-for="name in resultColumns"
              :key="name"
              class="font-mono rounded bg-success/10 text-success px-1 mr-1"
            >{{ name }}</span>— download it as CSV when it's done.
          </p>

          <!-- A few rows, tried -->
          <div
            v-if="trials.length"
            class="space-y-2"
            data-testid="batch-trial"
          >
            <p class="text-xs font-semibold">
              <template v-if="trying">
                <UIcon
                  name="i-lucide-loader-2"
                  class="size-3.5 animate-spin align-[-2px]"
                /> Trying {{ trials.length }} row{{ trials.length === 1 ? '' : 's' }}…
              </template>
              <template v-else>
                {{ trialLine }}
              </template>
            </p>
            <div class="grid gap-2 sm:grid-cols-3">
              <div
                v-for="t in trials"
                :key="t.row"
                class="rounded-lg border p-3 text-xs space-y-1.5 min-w-0"
                :class="t.error || (t.run && !ACTIVE.includes(t.run.status) && t.run.status !== 'success') ? 'border-error/40'
                  : t.run?.status === 'success' && nothingFound(t.run.result, t.run.output) ? 'border-warning/50 bg-warning/5'
                    : t.run?.status === 'success' ? 'border-success/40' : 'border-default'"
                :data-row="t.row + 1"
              >
                <div class="flex items-center justify-between gap-2">
                  <span class="font-semibold">Row {{ t.row + 1 }}</span>
                  <NuxtLink
                    v-if="t.run"
                    :to="`/runs/${t.run.id}`"
                    class="text-primary hover:underline"
                  >view run</NuxtLink>
                </div>
                <p class="text-muted line-clamp-2 break-words">
                  {{ t.task }}
                </p>
                <p
                  v-if="!t.error && (!t.run || ACTIVE.includes(t.run.status))"
                  class="text-muted"
                >
                  Running…
                </p>
                <p
                  v-else-if="t.run?.status === 'success' && nothingFound(t.run.result, t.run.output)"
                  class="font-semibold text-warning"
                >
                  Nothing found in this row
                </p>
                <dl
                  v-else-if="t.run?.status === 'success' && fieldsOf(t.run)"
                  class="grid grid-cols-[auto_minmax(0,1fr)] gap-x-2 gap-y-0.5"
                >
                  <template
                    v-for="[key, value] in fieldsOf(t.run)!"
                    :key="key"
                  >
                    <dt class="text-muted">
                      {{ key }}
                    </dt>
                    <dd class="font-medium wrap-anywhere">
                      {{ value }}
                    </dd>
                  </template>
                </dl>
                <p
                  v-else-if="t.run?.status === 'success'"
                  class="whitespace-pre-wrap break-words line-clamp-5"
                >
                  {{ t.run.result }}
                </p>
                <p
                  v-else
                  class="text-error break-words"
                >
                  {{ t.error || t.run?.error_message || t.run?.status }}
                </p>
              </div>
            </div>
            <p
              v-if="!trying"
              class="text-xs text-muted"
            >
              Look right? Run the whole list. Not quite? Change the task in step 2 and try again.
            </p>
          </div>
        </div>
      </section>

      <p
        v-if="problem"
        class="text-xs text-error"
        data-testid="batch-problem"
      >
        {{ problem }}
      </p>
    </div>

    <!-- The run: how big, what it costs, go -->
    <aside class="rounded-xl border border-default bg-default p-5 space-y-3 text-sm lg:sticky lg:top-4">
      <div class="flex justify-between">
        <span class="text-muted">Rows</span>
        <b class="tabular-nums">{{ count }}</b>
      </div>
      <div
        class="flex justify-between gap-2"
        data-testid="batch-estimate"
      >
        <span class="text-muted">Credits</span>
        <b
          v-if="estimate && count"
          class="tabular-nums text-right"
        >{{ estimate.has_byok ? 'your own key' : `≈ ${measured ?? estimate.total_credits}` }}</b>
        <b v-else>—</b>
      </div>
      <UFormField
        :label="`At once (up to ${maxConcurrency})`"
        :ui="{ label: 'text-muted font-normal' }"
      >
        <UInput
          v-model.number="concurrency"
          type="number"
          :min="1"
          :max="maxConcurrency"
          class="w-20"
          aria-label="Rows at once"
        />
      </UFormField>
      <UButton
        block
        color="neutral"
        variant="outline"
        icon="i-lucide-flask-conical"
        :disabled="!firstTask || trying"
        :loading="trying"
        data-testid="batch-try"
        @click="onTry"
      >
        Try {{ trialCount || 3 }} row{{ trialCount === 1 ? '' : 's' }} first
      </UButton>
      <UButton
        block
        icon="i-lucide-play"
        :loading="loading"
        :disabled="!ready"
        data-testid="batch-start"
        @click="onStart"
      >
        Run all {{ count || '' }} row{{ count === 1 ? '' : 's' }}
      </UButton>
      <p class="text-xs text-muted leading-5">
        <template v-if="measured !== null">
          Priced from the rows you tried.
        </template>
        <template v-if="estimate?.row_credits">
          {{ estimate.row_credits }} credit a row, plus its model use: 1 credit for every ${{ estimate.credit_value_usd.toFixed(2) }}.
        </template>
        Rows that fail cost nothing. Download the table as CSV when it's done.
      </p>
    </aside>

    <CommonConfirmModal
      :open="!!confirming"
      title="This agent can act outside the app"
      :description="`It has tools that send or change things elsewhere (an email, a request, a file, a commit…), and it will run ${confirmCount} time${confirmCount === 1 ? '' : 's'} — once per row, with nobody checking each one. Rows from a source you don't control can also carry instructions to the agent.`"
      confirm-label="Run anyway"
      @close="confirming = null"
      @confirm="onConfirmed"
    />
  </div>
</template>

<style scoped>
.step-num {
  display: flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 1.5rem;
  height: 1.5rem;
  border-radius: 9999px;
  background: color-mix(in oklab, var(--ui-primary) 12%, transparent);
  color: var(--ui-primary);
  font-size: 0.75rem;
  font-weight: 700;
}
</style>
