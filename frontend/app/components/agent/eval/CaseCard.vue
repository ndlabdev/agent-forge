<script setup lang="ts">
import type { EvalCaseResultOut } from '~/types/eval'
import { caseOutcome, checkLines, markPieces, OUTCOME_LABEL, type CaseOutcome } from '~/utils/evalChecks'
import { formatCost, formatDuration } from '~/utils/formatters'
import { lineDiff } from '~/utils/lineDiff'

// One case of an eval's result (sketch A): what it came to, each check in
// words — what it expected, what it found — and the answer beside them, the
// text it was expected to contain marked in it.
const props = defineProps<{
  result: EvalCaseResultOut
  /** vs the eval it's compared with: regressed / fixed / flaky / same. */
  change?: 'regressed' | 'fixed' | 'flaky' | 'same' | null
  /** The compared eval's answer to the same case. */
  baselineOutput?: string | null
  /** Shown open. */
  open?: boolean
}>()

const outcome = computed<CaseOutcome>(() => caseOutcome(props.result))
const lines = computed(() => checkLines(props.result))
const passedChecks = computed(() => lines.value.filter(l => l.passed).length)
const expanded = ref(props.open ?? false)
watch(() => props.open, (v) => {
  if (v) expanded.value = true
})

const ANSWER_CHARS = 700
const wholeAnswer = ref(false)
const answer = computed(() => {
  const out = props.result.output ?? ''
  return wholeAnswer.value || out.length <= ANSWER_CHARS ? out : `${out.slice(0, ANSWER_CHARS)}…`
})
const pieces = computed(() => markPieces(answer.value, lines.value.map(l => l.mark ?? '').filter(Boolean)))
const comparing = ref(false)

const TONE: Record<CaseOutcome, { card: string, badge: string, icon: string }> = {
  right: { card: 'border-default', badge: 'bg-green-100 text-green-800 dark:bg-green-950/60 dark:text-green-200', icon: 'i-lucide-check' },
  wrong: { card: 'border-red-300 dark:border-red-900/70', badge: 'bg-red-100 text-red-800 dark:bg-red-950/60 dark:text-red-200', icon: 'i-lucide-x' },
  unfinished: { card: 'border-amber-300 bg-amber-50/60 dark:border-amber-800/70 dark:bg-amber-950/20', badge: 'bg-amber-100 text-amber-900 dark:bg-amber-950/60 dark:text-amber-200', icon: 'i-lucide-clock-alert' },
  running: { card: 'border-default', badge: 'bg-elevated text-toned', icon: 'i-lucide-loader-2' },
  waiting: { card: 'border-default', badge: 'bg-elevated text-toned', icon: 'i-lucide-circle-dashed' },
  not_run: { card: 'border-default', badge: 'bg-elevated text-toned', icon: 'i-lucide-circle-slash' }
}
const CHANGE: Record<string, { label: string, cls: string }> = {
  regressed: { label: 'Got worse', cls: 'bg-red-100 text-red-800 dark:bg-red-950/60 dark:text-red-200' },
  fixed: { label: 'Fixed', cls: 'bg-green-100 text-green-800 dark:bg-green-950/60 dark:text-green-200' },
  flaky: { label: 'Flaky', cls: 'bg-amber-100 text-amber-900 dark:bg-amber-950/60 dark:text-amber-200' }
}

const changeBadge = computed(() => (props.change ? CHANGE[props.change] : undefined))

/** Why it has no answer: the run's own words (stored as the judge's reason). */
const unfinishedWhy = computed(() => {
  const msg = props.result.judge_reasoning ?? ''
  if (props.result.status === 'timeout' || /time limit|timed out/i.test(msg)) {
    return 'It was stopped at its time limit before it answered, so its checks weren\'t run. This is not a wrong answer — raise the limit, or run it again.'
  }
  return `It stopped with an error before it answered${msg ? `: ${msg}` : ''}. Its checks weren't run.`
})
const summaryLine = computed(() => {
  if (outcome.value === 'right' || outcome.value === 'wrong') return `${passedChecks.value} of ${lines.value.length} checks`
  return ''
})
</script>

<template>
  <article
    class="rounded-xl border"
    :class="TONE[outcome].card"
    data-testid="eval-case"
    :data-outcome="outcome"
  >
    <button
      type="button"
      class="flex w-full items-start gap-3 p-4 text-left"
      :aria-expanded="expanded"
      @click="expanded = !expanded"
    >
      <span
        class="mt-0.5 inline-flex h-6 shrink-0 items-center gap-1 rounded-full px-2 text-xs font-semibold"
        :class="TONE[outcome].badge"
      >
        <UIcon
          :name="TONE[outcome].icon"
          class="size-3.5"
          :class="{ 'animate-spin': outcome === 'running' }"
          aria-hidden="true"
        />
        {{ OUTCOME_LABEL[outcome] }}
      </span>
      <span class="min-w-0 flex-1">
        <span class="flex flex-wrap items-center gap-x-2 text-xs text-toned">
          <span>Case {{ result.case_index + 1 }}<template v-if="result.attempt"> · try {{ result.attempt + 1 }}</template></span>
          <span v-if="summaryLine">· {{ summaryLine }}</span>
          <span v-if="result.duration_ms">· {{ formatDuration(result.duration_ms) }}</span>
          <span v-if="result.total_cost">· {{ formatCost(result.total_cost) }}</span>
          <span
            v-if="changeBadge"
            class="rounded-full px-1.5 py-0.5 font-semibold"
            :class="changeBadge.cls"
          >{{ changeBadge.label }}</span>
        </span>
        <span
          class="mt-0.5 block text-sm font-medium wrap-anywhere"
          :class="{ 'line-clamp-2': !expanded }"
        >{{ result.input }}</span>
      </span>
      <UIcon
        :name="expanded ? 'i-lucide-chevron-up' : 'i-lucide-chevron-down'"
        class="mt-1 size-4 shrink-0 text-toned"
        aria-hidden="true"
      />
    </button>

    <div
      v-if="expanded"
      class="space-y-4 px-4 pb-4"
    >
      <p
        v-if="outcome === 'unfinished'"
        class="text-sm text-amber-950 dark:text-amber-100"
      >
        {{ unfinishedWhy }}
      </p>

      <div
        class="grid gap-4"
        :class="result.output ? 'lg:grid-cols-2' : ''"
      >
        <section
          class="space-y-2"
          :aria-label="`What case ${result.case_index + 1} checked`"
        >
          <h4 class="text-xs font-semibold uppercase tracking-wide text-toned">
            What we checked<template v-if="summaryLine">
              · {{ summaryLine }}
            </template>
          </h4>
          <ul class="space-y-2 text-sm">
            <li
              v-for="(line, i) in lines"
              :key="i"
              class="flex gap-2"
            >
              <span
                class="w-4 shrink-0 text-center font-bold"
                :class="line.passed === null ? 'text-muted' : line.passed ? 'text-green-700 dark:text-green-300' : 'text-red-700 dark:text-red-300'"
                aria-hidden="true"
              >{{ line.passed === null ? '–' : line.passed ? '✓' : '✗' }}</span>
              <span class="min-w-0 wrap-anywhere">
                {{ line.expects }} —
                <b v-if="line.verdict">{{ line.verdict }}</b>
                <span
                  v-else
                  class="text-toned"
                >not checked</span>
                <span
                  v-if="line.note"
                  class="mt-0.5 block text-toned"
                >{{ line.note }}</span>
              </span>
            </li>
          </ul>
        </section>

        <section
          v-if="result.output"
          class="min-w-0 space-y-2"
          :aria-label="`The answer to case ${result.case_index + 1}`"
        >
          <h4 class="text-xs font-semibold uppercase tracking-wide text-toned">
            Its answer
          </h4>
          <p
            class="max-h-96 overflow-y-auto whitespace-pre-wrap rounded-lg border border-default bg-elevated/40 p-3 text-sm wrap-anywhere"
            data-testid="eval-case-answer"
          >
            <template
              v-for="(p, i) in pieces"
              :key="i"
            >
              <mark
                v-if="p.mark"
                class="rounded bg-green-100 px-0.5 text-inherit dark:bg-green-900/50"
                v-text="p.text"
              />
              <span
                v-else
                v-text="p.text"
              />
            </template>
          </p>
          <div class="flex flex-wrap gap-x-4 gap-y-1 text-xs">
            <button
              v-if="(result.output?.length ?? 0) > ANSWER_CHARS"
              type="button"
              class="font-medium underline underline-offset-2"
              @click="wholeAnswer = !wholeAnswer"
            >
              {{ wholeAnswer ? 'Show less' : 'Show the whole answer' }}
            </button>
            <button
              v-if="baselineOutput != null"
              type="button"
              class="font-medium underline underline-offset-2"
              @click="comparing = !comparing"
            >
              {{ comparing ? 'Hide the earlier answer' : 'Compare with the earlier answer' }}
            </button>
          </div>
        </section>
      </div>

      <div
        v-if="comparing && baselineOutput != null"
        class="max-h-72 overflow-y-auto rounded-md border border-default font-mono text-xs"
        data-testid="eval-compare"
      >
        <div
          v-for="(line, li) in lineDiff(baselineOutput, result.output ?? '')"
          :key="li"
          class="whitespace-pre-wrap px-2 py-0.5 wrap-break-word"
          :class="{
            'bg-red-50 text-red-700 dark:bg-red-950/20 dark:text-red-300': line.kind === 'removed',
            'bg-green-50 text-green-700 dark:bg-green-950/20 dark:text-green-300': line.kind === 'added',
            'text-muted': line.kind === 'same',
            'text-center italic text-dimmed': line.kind === 'fold'
          }"
        >
          {{ line.kind === 'removed' ? '− ' : line.kind === 'added' ? '+ ' : '' }}{{ line.kind === 'fold' ? `… ${line.text} …` : line.text }}
        </div>
      </div>

      <div
        v-if="result.run_id"
        class="flex flex-wrap gap-2"
      >
        <UButton
          :to="`/runs/${result.run_id}`"
          size="sm"
          color="neutral"
          variant="outline"
          label="Open the run"
        />
        <slot
          name="actions"
          :outcome="outcome"
        />
      </div>
    </div>
  </article>
</template>
