<script setup lang="ts">
import {
  useEvalSuitesQuery,
  useDeleteEvalSuiteMutation,
  useEvalRunsQuery,
  useStartEvalRunMutation,
  useEvalRunDetailQuery,
  useCancelEvalRunMutation,
  useEvalEstimateQuery
} from '~/queries/useEvals'
import type { EvalStatus, EvalSuiteOut } from '~/types/eval'
import { downloadSuite } from '~/utils/evalCases'
import { lineDiff } from '~/utils/lineDiff'
import type { BadgeColor } from '~/types/ui'
import { getErrorMessage } from '~/utils/error'
import { useUserQuery } from '~/queries/useUser'

const props = defineProps<{ agentId: string, multiStep?: boolean }>()
const toast = useToast()

// ── Tier gate (Pro+) — defense-in-depth alongside the nav-level filter ──
const { data: userData } = useUserQuery()
const tierBlocked = computed(() => (userData.value?.data?.tier ?? 'free') === 'free')

const { data: suitesData, isLoading } = useEvalSuitesQuery(() => props.agentId)
const suites = computed(() => suitesData.value?.data ?? [])

const selectedSuiteId = ref<string | null>(null)
const selectedRunId = ref<string | null>(null)
const modalOpen = ref(false)

watchEffect(() => {
  if (!selectedSuiteId.value && suites.value.length) selectedSuiteId.value = suites.value[0]!.id
})

const deleteSuite = useDeleteEvalSuiteMutation(() => props.agentId)
const startRun = useStartEvalRunMutation(() => props.agentId)
const cancelRun = useCancelEvalRunMutation(() => props.agentId)

const { data: runsData } = useEvalRunsQuery(() => props.agentId, () => selectedSuiteId.value ?? '')
const runs = computed(() => runsData.value?.data ?? [])

const { data: estimateData } = useEvalEstimateQuery(() => props.agentId, () => selectedSuiteId.value)
const estimate = computed(() => estimateData.value?.data ?? null)

const { data: runDetailData } = useEvalRunDetailQuery(() => props.agentId, () => selectedRunId.value)
const runDetail = computed(() => runDetailData.value?.data ?? null)

// Knowledge metrics across the run's cases: retrieval hit@k (retrieves_source)
// and citation accuracy (cites_source). Hidden when the suite has neither.
const ragMetrics = computed(() => {
  const tally = { retrieves_source: [0, 0], cites_source: [0, 0] } as Record<string, [number, number]>
  for (const cr of runDetail.value?.case_results ?? []) {
    for (const a of cr.assertions ?? []) {
      const t = tally[a.type]
      if (!t) continue
      t[1] += 1
      if (a.passed) t[0] += 1
    }
  }
  return [
    { label: 'Retrieval hit@k', value: tally.retrieves_source! },
    { label: 'Citations', value: tally.cites_source! }
  ].filter(m => m.value[1] > 0)
})

// A case: pending → running → scoring → success / error / timeout, or cancelled.
const SCORED_CASE = new Set(['success', 'error', 'timeout'])
const isScored = (status: string | null | undefined) => !status || SCORED_CASE.has(status)
const CASE_STATUS_WORDS: Record<string, string> = {
  pending: 'waiting', running: 'running', scoring: 'scoring', cancelled: 'not run', error: 'error', timeout: 'timed out'
}
function caseIcon(cr: { status: string | null, passed: boolean }) {
  if (cr.status === 'pending') return 'i-lucide-circle-dashed'
  if (cr.status === 'running' || cr.status === 'scoring') return 'i-lucide-loader-2'
  if (cr.status === 'cancelled') return 'i-lucide-circle-slash'
  return cr.passed ? 'i-lucide-check-circle' : 'i-lucide-x-circle'
}
function caseIconClass(cr: { status: string | null, passed: boolean }) {
  if (!isScored(cr.status)) return 'text-muted'
  return cr.passed ? 'text-success' : 'text-error'
}

const STATUS_COLOR: Record<EvalStatus, BadgeColor> = {
  draft: 'neutral', running: 'info', completed: 'success', failed: 'error', cancelled: 'warning', partial: 'warning'
}

// The suite being edited in the modal (none: a new suite).
const editingSuite = ref<EvalSuiteOut | null>(null)

// Which cases of a result to show, and which are open next to the baseline's answer.
type CaseFilter = 'all' | 'failed' | 'regressed' | 'flaky'
const caseFilter = ref<CaseFilter>('all')
const comparing = ref(new Set<number>())
function toggleCompare(idx: number) {
  const next = new Set(comparing.value)
  if (next.has(idx)) next.delete(idx)
  else next.add(idx)
  comparing.value = next
}
const shownCases = computed(() => (runDetail.value?.case_results ?? []).filter((cr) => {
  const r = runDetail.value?.regressions?.[cr.case_index]
  if (caseFilter.value === 'failed') return isScored(cr.status) && !cr.passed
  if (caseFilter.value === 'regressed') return r === 'regressed'
  if (caseFilter.value === 'flaky') return r === 'flaky'
  return true
}))
const FILTERS: { label: string, value: CaseFilter }[] = [
  { label: 'All', value: 'all' }, { label: 'Failed', value: 'failed' },
  { label: 'Regressed', value: 'regressed' }, { label: 'Flaky', value: 'flaky' }
]

// Run every case three times: a case whose runs disagree is shown as flaky, not as a regression.
const repeatThrice = ref(false)

async function onRun() {
  if (!selectedSuiteId.value) return
  try {
    const res = await startRun.mutateAsync({ suiteId: selectedSuiteId.value, repeats: repeatThrice.value ? 3 : 1 })
    selectedRunId.value = res.data.id
    toast.add({ title: 'Eval started', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to start', description: getErrorMessage(err), color: 'error' })
  }
}

async function onDeleteSuite(id: string) {
  try {
    await deleteSuite.mutateAsync(id)
    if (selectedSuiteId.value === id) {
      selectedSuiteId.value = null
      selectedRunId.value = null
    }
    toast.add({ title: 'Suite deleted', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Failed to delete', description: getErrorMessage(err), color: 'error' })
  }
}

function regressionBadge(idx: number): { label: string, color: BadgeColor } | null {
  const r = runDetail.value?.regressions?.[idx]
  if (r === 'regressed') return { label: 'Regression', color: 'error' }
  if (r === 'fixed') return { label: 'Fixed', color: 'success' }
  if (r === 'flaky') return { label: 'Flaky', color: 'warning' }
  return null
}
</script>

<template>
  <!-- Tier gate: Pro+ required -->
  <div
    v-if="tierBlocked"
    class="flex flex-col items-center justify-center gap-3 rounded-xl border border-default bg-muted/20 p-8 text-center"
  >
    <UIcon
      name="i-lucide-lock"
      class="size-8 text-muted"
    />
    <div>
      <p class="text-sm font-semibold">
        Upgrade to Pro
      </p>
      <p class="text-xs text-muted mt-1">
        Run golden-test eval suites to catch agent regressions before they ship.
      </p>
    </div>
    <UButton
      to="/settings/billing"
      size="sm"
      color="primary"
    >
      View Plans
    </UButton>
  </div>

  <div
    v-else
    class="space-y-4"
  >
    <div class="flex items-center justify-between">
      <div>
        <h2 class="text-base font-semibold">
          Eval Harness
        </h2>
        <p class="text-xs text-muted mt-0.5">
          Golden test cases scored by assertions + an LLM judge. Re-run after changes to catch regressions.
        </p>
        <p class="text-xs text-muted mt-0.5">
          Tools that send, write or pay (email, Slack, HTTP, files…) don't really run in an eval — they answer as if they had. Searching and reading do run.
        </p>
      </div>
      <UButton
        icon="i-lucide-plus"
        size="sm"
        @click="modalOpen = true"
      >
        New suite
      </UButton>
    </div>

    <div
      v-if="isLoading"
      class="space-y-2"
    >
      <USkeleton
        v-for="i in 3"
        :key="i"
        class="h-10 rounded"
      />
    </div>

    <div
      v-else-if="!suites.length"
      class="rounded-xl border border-dashed border-default p-8 text-center text-muted"
    >
      <UIcon
        name="i-lucide-clipboard-check"
        class="size-8 mx-auto mb-2 opacity-50"
      />
      <p class="text-sm">
        No eval suites yet. Create one to start testing this agent.
      </p>
    </div>

    <div
      v-else
      class="grid grid-cols-1 lg:grid-cols-3 gap-4"
    >
      <!-- Suites + runs -->
      <div class="space-y-3 lg:col-span-1">
        <div
          v-for="s in suites"
          :key="s.id"
          class="rounded-lg border p-3 cursor-pointer transition-colors"
          :class="selectedSuiteId === s.id ? 'border-primary bg-primary/5' : 'border-default'"
          @click="selectedSuiteId = s.id; selectedRunId = null"
        >
          <div class="flex items-center justify-between gap-2">
            <span class="text-sm font-medium truncate">{{ s.name }}</span>
            <div class="flex shrink-0">
              <UButton
                icon="i-lucide-pencil"
                size="xs"
                variant="ghost"
                color="neutral"
                aria-label="Edit suite"
                @click.stop="editingSuite = s; modalOpen = true"
              />
              <UButton
                icon="i-lucide-download"
                size="xs"
                variant="ghost"
                color="neutral"
                aria-label="Export suite"
                @click.stop="downloadSuite(s)"
              />
              <UButton
                icon="i-lucide-trash-2"
                size="xs"
                variant="ghost"
                color="error"
                aria-label="Delete suite"
                @click.stop="onDeleteSuite(s.id)"
              />
            </div>
          </div>
          <p class="text-xs text-muted">
            {{ s.cases.length }} case{{ s.cases.length === 1 ? '' : 's' }}
          </p>
        </div>

        <div
          v-if="selectedSuiteId"
          class="pt-2 space-y-2"
        >
          <UButton
            icon="i-lucide-play"
            size="sm"
            block
            :loading="startRun.isPending.value"
            @click="onRun"
          >
            Run eval
          </UButton>
          <UCheckbox
            v-model="repeatThrice"
            label="Run each case 3 times"
            description="Shows which cases are flaky. Costs three times as much."
            size="xs"
          />
          <p
            v-if="estimate"
            class="text-xs text-muted text-center"
          >
            <template v-if="estimate.byok">
              Uses your own API key (no credits)
            </template>
            <template v-else>
              ≈ {{ estimate.estimated_credits }} credit{{ estimate.estimated_credits === 1 ? '' : 's' }}
              <template v-if="estimate.judge_credits">
                (incl. {{ estimate.judge_credits }} for model-judged checks)
              </template>
              <template v-if="estimate.research_cases">
                ({{ estimate.cases }} cases, {{ estimate.research_cases }} Deep Research)
              </template>
              <template v-else>
                ({{ estimate.cases }} × {{ estimate.credit_per_case }})
              </template>
            </template>
          </p>
          <p class="text-xs font-medium text-muted px-1">
            Runs
          </p>
          <button
            v-for="r in runs"
            :key="r.id"
            class="w-full flex items-center justify-between gap-2 rounded-md px-2.5 py-1.5 text-left text-sm hover:bg-muted/40"
            :class="{ 'bg-muted/40': selectedRunId === r.id }"
            @click="selectedRunId = r.id"
          >
            <UBadge
              :color="STATUS_COLOR[r.status]"
              variant="subtle"
              size="xs"
            >
              {{ r.status }}
            </UBadge>
            <span class="text-xs text-muted tabular-nums">
              {{ r.passed }}/{{ r.total_cases }} pass
            </span>
          </button>
        </div>
      </div>

      <!-- Run detail -->
      <div class="lg:col-span-2">
        <div
          v-if="!runDetail"
          class="rounded-xl border border-dashed border-default p-8 text-center text-muted text-sm"
        >
          Select or start a run to see results.
        </div>
        <div
          v-else
          class="space-y-3"
        >
          <p
            v-if="(runDetail.status === 'partial' || runDetail.status === 'failed') && runDetail.error_message"
            class="text-sm text-amber-700 dark:text-amber-300"
            data-testid="eval-run-note"
          >
            {{ runDetail.error_message }}
          </p>
          <div class="flex flex-wrap items-center gap-3 rounded-lg border border-default p-3">
            <UBadge
              :color="STATUS_COLOR[runDetail.status]"
              variant="subtle"
            >
              {{ runDetail.status }}
            </UBadge>
            <span class="text-sm">
              <strong>{{ runDetail.passed }}</strong> passed ·
              <strong>{{ runDetail.failed }}</strong> failed
              <template v-if="runDetail.flaky"> · <strong>{{ runDetail.flaky }}</strong> flaky</template>
            </span>
            <span
              v-if="runDetail.agent_version"
              class="text-xs text-muted"
              data-testid="eval-versions"
            >agent v{{ runDetail.agent_version }}<template v-if="runDetail.baseline"> · compared with v{{ runDetail.baseline.agent_version ?? '?' }} ({{ formatTimeAgo(runDetail.baseline.created_at) }})</template></span>
            <span
              v-if="runDetail.avg_score != null"
              class="text-sm text-muted"
            >avg score {{ runDetail.avg_score }}</span>
            <span
              v-for="m in ragMetrics"
              :key="m.label"
              class="text-sm text-muted"
            >{{ m.label }} <strong class="text-default">{{ m.value[0] }}/{{ m.value[1] }}</strong></span>
            <span class="text-xs text-muted tabular-nums ml-auto">
              {{ runDetail.completed_cases }}/{{ runDetail.total_cases }} done · {{ runDetail.total_credits_used }} cr
            </span>
            <UButton
              v-if="runDetail.status === 'running'"
              size="xs"
              color="warning"
              variant="soft"
              @click="cancelRun.mutateAsync(runDetail.id)"
            >
              Cancel
            </UButton>
          </div>

          <div
            class="flex flex-wrap gap-1"
            data-testid="eval-filter"
          >
            <UButton
              v-for="f in FILTERS"
              :key="f.value"
              size="xs"
              :variant="caseFilter === f.value ? 'solid' : 'ghost'"
              color="neutral"
              @click="caseFilter = f.value"
            >
              {{ f.label }}
            </UButton>
          </div>
          <p
            v-if="!shownCases.length"
            class="text-sm text-muted"
          >
            No case here.
          </p>
          <div
            v-for="cr in shownCases"
            :key="cr.id"
            class="rounded-lg border p-3 space-y-1"
            :class="!isScored(cr.status) || cr.passed ? 'border-default' : 'border-red-200 dark:border-red-900/50'"
            data-testid="eval-case"
          >
            <div class="flex items-center gap-2">
              <UIcon
                :name="caseIcon(cr)"
                :class="[caseIconClass(cr), cr.status === 'running' || cr.status === 'scoring' ? 'animate-spin' : '']"
                class="size-4 shrink-0"
              />
              <span class="text-sm font-medium">Case {{ cr.case_index + 1 }}</span>
              <span
                v-if="cr.score != null"
                class="text-xs text-muted"
              >score {{ cr.score }}</span>
              <UBadge
                v-if="regressionBadge(cr.case_index)"
                :color="regressionBadge(cr.case_index)!.color"
                variant="subtle"
                size="xs"
              >
                {{ regressionBadge(cr.case_index)!.label }}
              </UBadge>
              <span
                v-if="cr.status && cr.status !== 'success'"
                class="text-xs ml-auto"
                :class="isScored(cr.status) ? 'text-error' : 'text-muted'"
              >{{ CASE_STATUS_WORDS[cr.status] ?? cr.status }}</span>
            </div>
            <p class="text-xs text-muted truncate">
              {{ cr.input }}
            </p>
            <div
              v-if="cr.assertions?.length"
              class="flex flex-wrap gap-1.5"
            >
              <UBadge
                v-for="(a, ai) in cr.assertions"
                :key="ai"
                :color="a.passed ? 'success' : 'error'"
                variant="subtle"
                size="xs"
                :title="a.detail || undefined"
              >
                {{ a.type }}{{ a.passed ? ' ✓' : ' ✗' }}
              </UBadge>
            </div>
            <p
              v-if="cr.judge_reasoning"
              class="text-xs text-muted italic"
            >
              Judge: {{ cr.judge_reasoning }}
            </p>
            <UButton
              v-if="runDetail.baseline_outputs?.[cr.case_index] !== undefined && cr.output != null"
              size="xs"
              variant="link"
              color="neutral"
              class="px-0"
              @click="toggleCompare(cr.case_index)"
            >
              {{ comparing.has(cr.case_index) ? 'Hide comparison' : 'Compare with the baseline\'s answer' }}
            </UButton>
            <div
              v-if="comparing.has(cr.case_index)"
              class="rounded-md border border-default text-xs font-mono max-h-72 overflow-y-auto"
              data-testid="eval-compare"
            >
              <div
                v-for="(line, li) in lineDiff(runDetail.baseline_outputs?.[cr.case_index] ?? '', cr.output ?? '')"
                :key="li"
                class="px-2 py-0.5 whitespace-pre-wrap break-words"
                :class="{
                  'bg-red-50 dark:bg-red-950/20 text-red-700 dark:text-red-300': line.kind === 'removed',
                  'bg-green-50 dark:bg-green-950/20 text-green-700 dark:text-green-300': line.kind === 'added',
                  'text-muted': line.kind === 'same',
                  'text-dimmed italic text-center': line.kind === 'fold'
                }"
              >
                {{ line.kind === 'removed' ? '− ' : line.kind === 'added' ? '+ ' : '' }}{{ line.kind === 'fold' ? `… ${line.text} …` : line.text }}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <AgentEvalSuiteModal
      :open="modalOpen"
      :agent-id="agentId"
      :multi-step="multiStep"
      :suite="editingSuite"
      @close="modalOpen = false; editingSuite = null"
      @saved="modalOpen = false; editingSuite = null"
    />
  </div>
</template>
