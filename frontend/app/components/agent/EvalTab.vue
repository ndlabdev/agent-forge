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

// focus: show this eval of this suite (one just started from elsewhere).
const props = defineProps<{ agentId: string, multiStep?: boolean, focus?: { suiteId: string, runId: string } | null }>()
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
const selectedSuite = computed(() => suites.value.find(s => s.id === selectedSuiteId.value) ?? null)

// The newest run of the suite is shown unless another one was picked — or
// one just started elsewhere is on its way into the list (focus).
const awaitedRunId = ref<string | null>(null)
watch(runs, (list) => {
  if (awaitedRunId.value) {
    if (!list.some(r => r.id === awaitedRunId.value)) return
    selectedRunId.value = awaitedRunId.value
    awaitedRunId.value = null
    return
  }
  if (!list.length) {
    selectedRunId.value = null
    return
  }
  if (!list.some(r => r.id === selectedRunId.value)) selectedRunId.value = list[0]!.id
}, { immediate: true })

function selectSuite(id: string) {
  if (selectedSuiteId.value === id) return
  selectedSuiteId.value = id
  selectedRunId.value = null
}

watch(() => props.focus, (focus) => {
  if (!focus) return
  selectSuite(focus.suiteId)
  selectedRunId.value = focus.runId
  if (!runs.value.some(r => r.id === focus.runId)) awaitedRunId.value = focus.runId
}, { immediate: true })

// Runs of the suite: the newest few, the rest on demand.
const showAllRuns = ref(false)
const shownRuns = computed(() => showAllRuns.value ? runs.value : runs.value.slice(0, 5))

const suiteItems = computed(() => suites.value.map(s => ({
  label: `${s.name} · ${s.cases.length} case${s.cases.length === 1 ? '' : 's'}`, value: s.id
})))

function editSuite(s: EvalSuiteOut | null) {
  editingSuite.value = s
  modalOpen.value = true
}

function suiteMenu(s: EvalSuiteOut) {
  return [[
    { label: 'Edit', icon: 'i-lucide-pencil', onSelect: () => editSuite(s) },
    { label: 'Export JSON', icon: 'i-lucide-download', onSelect: () => downloadSuite(s) }
  ], [
    { label: 'Delete', icon: 'i-lucide-trash-2', color: 'error' as const, onSelect: () => onDeleteSuite(s.id) }
  ]]
}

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
    <!-- The tab's title and what it is are in the page header: here only what to do. -->
    <div class="flex flex-wrap items-center justify-between gap-3">
      <p class="text-xs text-muted max-w-2xl">
        <UIcon
          name="i-lucide-shield-check"
          class="size-3.5 align-text-bottom"
        />
        Tools that send, write or pay (email, Slack, HTTP, files…) don't really run in an eval — they answer as if they had. Searching and reading do run.
      </p>
      <UButton
        icon="i-lucide-plus"
        size="sm"
        class="shrink-0"
        @click="editSuite(null)"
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
        No eval suites yet. Create one, or use "Add to test suite" on a run you liked.
      </p>
    </div>

    <div
      v-else
      class="grid grid-cols-1 lg:grid-cols-[minmax(0,15rem)_minmax(0,1fr)] gap-4 items-start"
    >
      <!-- Suites: a picker on a phone, a compact list beside the results otherwise -->
      <div class="flex gap-2 lg:hidden">
        <USelect
          :model-value="selectedSuiteId ?? undefined"
          :items="suiteItems"
          value-key="value"
          aria-label="Eval suite"
          class="flex-1 min-w-0"
          data-testid="eval-suite-picker"
          @update:model-value="(v: string) => selectSuite(v)"
        />
        <UDropdownMenu
          v-if="selectedSuite"
          :items="suiteMenu(selectedSuite)"
        >
          <UButton
            icon="i-lucide-ellipsis"
            color="neutral"
            variant="outline"
            aria-label="Suite actions"
          />
        </UDropdownMenu>
      </div>
      <nav
        class="hidden lg:block rounded-lg border border-default divide-y divide-default lg:sticky lg:top-4 max-h-[70vh] overflow-y-auto"
        aria-label="Eval suites"
        data-testid="eval-suites"
      >
        <div
          v-for="s in suites"
          :key="s.id"
          class="group flex items-center gap-1 pr-1"
          :class="selectedSuiteId === s.id ? 'bg-primary/5' : 'hover:bg-elevated/50'"
        >
          <button
            type="button"
            class="flex-1 min-w-0 text-left px-3 py-2"
            :aria-current="selectedSuiteId === s.id ? 'true' : undefined"
            @click="selectSuite(s.id)"
          >
            <span
              class="block text-sm truncate"
              :class="selectedSuiteId === s.id ? 'font-semibold text-primary' : 'font-medium'"
            >{{ s.name }}</span>
            <span class="block text-xs text-muted">
              {{ s.cases.length }} case{{ s.cases.length === 1 ? '' : 's' }}<template v-if="s.auto_run"> · auto</template>
            </span>
          </button>
          <UDropdownMenu :items="suiteMenu(s)">
            <UButton
              icon="i-lucide-ellipsis"
              size="xs"
              variant="ghost"
              color="neutral"
              :aria-label="`Actions for ${s.name}`"
              class="opacity-60 group-hover:opacity-100"
            />
          </UDropdownMenu>
        </div>
      </nav>

      <!-- The selected suite: run it, its runs, the run picked -->
      <section
        v-if="selectedSuite"
        class="space-y-3 min-w-0"
      >
        <div class="rounded-lg border border-default p-4 space-y-3">
          <div class="flex flex-wrap items-start justify-between gap-3">
            <div class="min-w-0">
              <h3 class="text-base font-semibold truncate">
                {{ selectedSuite.name }}
              </h3>
              <p class="text-xs text-muted">
                {{ selectedSuite.cases.length }} case{{ selectedSuite.cases.length === 1 ? '' : 's' }}
                <template v-if="selectedSuite.revision && selectedSuite.revision > 1">
                  · revision {{ selectedSuite.revision }}
                </template>
                <template v-if="selectedSuite.auto_run">
                  · runs after every change to the agent
                </template>
              </p>
            </div>
            <div class="flex items-center gap-2">
              <UButton
                icon="i-lucide-pencil"
                size="sm"
                variant="ghost"
                color="neutral"
                @click="editSuite(selectedSuite)"
              >
                Edit
              </UButton>
              <UButton
                icon="i-lucide-play"
                size="sm"
                :loading="startRun.isPending.value"
                data-testid="eval-run"
                @click="onRun"
              >
                Run eval
              </UButton>
            </div>
          </div>
          <div class="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
            <UCheckbox
              v-model="repeatThrice"
              label="Run each case 3 times (shows flaky cases, costs 3×)"
              size="xs"
            />
            <p
              v-if="estimate"
              class="text-xs text-muted"
            >
              <template v-if="estimate.byok">
                Uses your own API key (no credits)
              </template>
              <template v-else>
                ≈ {{ estimate.estimated_credits * (repeatThrice ? 3 : 1) }} credits
                ({{ estimate.cases }} × {{ estimate.credit_per_case }}<template v-if="estimate.judge_credits">
                  + {{ estimate.judge_credits }} judged
                </template><template v-if="repeatThrice">
                  , × 3
                </template>)
              </template>
            </p>
          </div>
        </div>

        <!-- Runs of this suite, newest first — right under the suite -->
        <div
          v-if="runs.length"
          class="rounded-lg border border-default overflow-hidden"
          data-testid="eval-runs"
        >
          <div class="px-3 py-2 text-xs font-medium text-muted bg-elevated/40 flex items-center justify-between">
            <span>Runs ({{ runs.length }})</span>
            <UButton
              v-if="runs.length > 5"
              size="xs"
              variant="link"
              color="neutral"
              class="px-0"
              @click="showAllRuns = !showAllRuns"
            >
              {{ showAllRuns ? 'Show fewer' : `Show all ${runs.length}` }}
            </UButton>
          </div>
          <button
            v-for="r in shownRuns"
            :key="r.id"
            type="button"
            class="w-full grid grid-cols-[6.5rem_minmax(0,1fr)_auto] items-center gap-3 px-3 py-2 text-left text-sm border-t border-default"
            :class="selectedRunId === r.id ? 'bg-primary/5' : 'hover:bg-elevated/50'"
            data-testid="eval-run-row"
            @click="selectedRunId = r.id"
          >
            <UBadge
              :color="STATUS_COLOR[r.status]"
              variant="subtle"
              size="sm"
              class="justify-center"
            >
              {{ r.status }}
            </UBadge>
            <span class="flex items-center gap-2 min-w-0">
              <span class="h-1.5 flex-1 max-w-40 rounded-full bg-elevated overflow-hidden flex">
                <span
                  class="bg-success"
                  :style="{ width: `${r.total_cases ? (r.passed / (r.total_cases / (r.repeats || 1))) * 100 : 0}%` }"
                />
                <span
                  class="bg-warning"
                  :style="{ width: `${r.total_cases ? ((r.flaky || 0) / (r.total_cases / (r.repeats || 1))) * 100 : 0}%` }"
                />
                <span
                  class="bg-error"
                  :style="{ width: `${r.total_cases ? (r.failed / (r.total_cases / (r.repeats || 1))) * 100 : 0}%` }"
                />
              </span>
              <span class="text-xs tabular-nums">
                {{ r.passed }}/{{ Math.round(r.total_cases / (r.repeats || 1)) }} pass
                <template v-if="r.flaky"> · {{ r.flaky }} flaky</template>
              </span>
            </span>
            <span class="text-xs text-muted tabular-nums text-right">
              <UBadge
                v-if="r.draft_fields?.length"
                color="info"
                variant="subtle"
                size="sm"
                class="mr-1"
              >unsaved</UBadge>
              <template v-if="r.agent_version">v{{ r.agent_version }} · </template>{{ formatTimeAgo(r.created_at) }}
            </span>
          </button>
        </div>

        <!-- The run picked -->
        <div
          v-if="!runDetail"
          class="rounded-xl border border-dashed border-default p-8 text-center text-muted text-sm"
        >
          {{ runs.length ? 'Loading the run…' : 'No runs yet — press Run eval.' }}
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
          <AgentEvalDraftBanner
            v-if="runDetail.draft"
            :agent-id="agentId"
            :eval-run="runDetail"
          />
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
            ><template v-if="runDetail.draft">unsaved changes to </template>agent v{{ runDetail.agent_version }}<template v-if="runDetail.baseline"> · compared with v{{ runDetail.baseline.agent_version ?? '?' }}<template v-if="runDetail.draft"> as saved</template> ({{ formatTimeAgo(runDetail.baseline.created_at) }})</template></span>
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
      </section>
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
