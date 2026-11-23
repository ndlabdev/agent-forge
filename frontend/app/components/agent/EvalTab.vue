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
import type { EvalCaseResultOut, EvalStatus, EvalSuiteOut } from '~/types/eval'
import { caseOutcome, type CaseOutcome } from '~/utils/evalChecks'
import { downloadSuite } from '~/utils/evalCases'
import type { BadgeColor } from '~/types/ui'
import { getErrorMessage } from '~/utils/error'

// focus: show this eval of this suite (one just started from elsewhere).
const props = defineProps<{ agentId: string, multiStep?: boolean, focus?: { suiteId: string, runId: string } | null }>()
const toast = useToast()

// ── Tier gate (Pro+) — defense-in-depth alongside the nav-level filter ──
const { blocked: tierBlocked } = useAgentPlan(() => props.agentId)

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

const STATUS_COLOR: Record<EvalStatus, BadgeColor> = {
  draft: 'neutral', running: 'info', completed: 'success', failed: 'error', cancelled: 'warning', partial: 'warning'
}

// The suite being edited in the modal (none: a new suite).
const editingSuite = ref<EvalSuiteOut | null>(null)

// The result's cases, one group per case (several tries when it ran 3 times):
// the try shown is the first that isn't right, so a problem is in view.
type Group = { index: number, outcome: CaseOutcome, shown: EvalCaseResultOut }
const RANK: Record<CaseOutcome, number> = { wrong: 0, unfinished: 1, running: 2, waiting: 3, not_run: 4, right: 5 }
const groups = computed<Group[]>(() => {
  const byCase = new Map<number, EvalCaseResultOut[]>()
  for (const cr of runDetail.value?.case_results ?? []) byCase.set(cr.case_index, [...(byCase.get(cr.case_index) ?? []), cr])
  return [...byCase.entries()].sort((x, y) => x[0] - y[0]).map(([index, tries]) => {
    const shown = [...tries].sort((x, y) => RANK[caseOutcome(x)] - RANK[caseOutcome(y)])[0]!
    return { index, outcome: caseOutcome(shown), shown }
  })
})
const tally = computed(() => {
  const t = { total: groups.value.length, right: 0, wrong: 0, unfinished: 0, pending: 0 }
  for (const g of groups.value) {
    if (g.outcome === 'right') t.right++
    else if (g.outcome === 'wrong') t.wrong++
    else if (g.outcome === 'unfinished') t.unfinished++
    else if (g.outcome !== 'not_run') t.pending++
  }
  return t
})
const changes = computed(() => {
  const r = Object.values(runDetail.value?.regressions ?? {})
  return { regressed: r.filter(x => x === 'regressed').length, fixed: r.filter(x => x === 'fixed').length }
})

type CaseFilter = 'look' | 'right' | 'all'
const needsLook = (g: Group) => g.outcome === 'wrong' || g.outcome === 'unfinished'
  || ['regressed', 'flaky'].includes(runDetail.value?.regressions?.[g.index] ?? '')
const caseFilter = ref<CaseFilter>('look')
const filters = computed(() => [
  { value: 'look' as const, label: 'Needs a look', count: groups.value.filter(needsLook).length },
  { value: 'right' as const, label: 'Right', count: groups.value.filter(g => g.outcome === 'right').length },
  { value: 'all' as const, label: 'All', count: groups.value.length }
])
// A new result opens on what needs a look — or on everything when nothing does.
watch(() => runDetail.value?.id, () => {
  caseFilter.value = groups.value.some(needsLook) || !groups.value.length ? 'look' : 'all'
})
const shownGroups = computed(() => groups.value.filter(g =>
  caseFilter.value === 'all' || (caseFilter.value === 'right' ? g.outcome === 'right' && !needsLook(g) : needsLook(g))))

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
            <span class="block text-xs text-toned">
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

        <!-- The run picked (docs/features/evals.md §4, sketch A) -->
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
          <section
            class="space-y-3 rounded-xl border border-default bg-elevated/30 p-4"
            aria-label="Result"
            data-testid="eval-summary"
          >
            <div class="flex flex-wrap items-baseline gap-x-4 gap-y-1">
              <p class="text-2xl font-bold tabular-nums">
                {{ tally.right }} of {{ tally.total }} right
              </p>
              <p
                v-if="tally.unfinished"
                class="text-sm font-semibold text-amber-800 dark:text-amber-300"
              >
                {{ tally.unfinished }} didn't finish
              </p>
              <p
                class="text-sm"
                :class="tally.wrong ? 'font-semibold text-red-700 dark:text-red-300' : 'text-toned'"
              >
                {{ tally.wrong }} wrong answer{{ tally.wrong === 1 ? '' : 's' }}
              </p>
              <p
                v-if="tally.pending"
                class="text-sm text-toned"
              >
                {{ tally.pending }} still running
              </p>
              <UButton
                v-if="runDetail.status === 'running'"
                size="xs"
                color="warning"
                variant="soft"
                class="ml-auto"
                @click="cancelRun.mutateAsync(runDetail.id)"
              >
                Cancel
              </UButton>
            </div>
            <div
              v-if="tally.total"
              class="flex h-2.5 gap-0.5 overflow-hidden rounded-full bg-elevated"
              role="img"
              :aria-label="`${tally.right} right, ${tally.wrong} wrong, ${tally.unfinished} didn't finish, ${tally.pending} still running`"
            >
              <div
                v-if="tally.right"
                class="bg-green-700"
                :style="{ flex: tally.right }"
              />
              <div
                v-if="tally.wrong"
                class="bg-red-700"
                :style="{ flex: tally.wrong }"
              />
              <div
                v-if="tally.unfinished"
                class="bg-amber-500"
                :style="{ flex: tally.unfinished }"
              />
              <div
                v-if="tally.pending"
                class="bg-elevated"
                :style="{ flex: tally.pending }"
              />
            </div>
            <p class="text-xs text-toned">
              <template v-if="runDetail.draft">
                Unsaved changes to
              </template><template v-else>
                Agent
              </template> v{{ runDetail.agent_version ?? '?' }} · {{ formatTimeAgo(runDetail.created_at) }} · {{ runDetail.total_credits_used }} credits
              <template v-if="runDetail.flaky">
                · {{ runDetail.flaky }} flaky (its runs disagreed)
              </template>
              <template
                v-for="m in ragMetrics"
                :key="m.label"
              >
                · {{ m.label }} {{ m.value[0] }}/{{ m.value[1] }}
              </template>
            </p>
            <p
              class="text-sm"
              data-testid="eval-versions"
            >
              <template v-if="runDetail.baseline">
                Compared with v{{ runDetail.baseline.agent_version ?? '?' }}<template v-if="runDetail.draft">
                  as saved
                </template> ({{ formatTimeAgo(runDetail.baseline.created_at) }}):
                <b
                  v-if="changes.regressed"
                  class="text-red-700 dark:text-red-300"
                >{{ changes.regressed }} got worse</b><template v-if="changes.regressed && changes.fixed">
                  ·
                </template><b
                  v-if="changes.fixed"
                  class="text-green-700 dark:text-green-300"
                >{{ changes.fixed }} fixed</b><template v-if="!changes.regressed && !changes.fixed">
                  no case changed.
                </template>
              </template>
              <span
                v-else
                class="text-toned"
              >Nothing earlier to compare with — run it again after your next change and what got better or worse shows here.</span>
            </p>
          </section>

          <div
            class="flex flex-wrap gap-2"
            role="group"
            aria-label="Show"
            data-testid="eval-filter"
          >
            <UButton
              v-for="f in filters"
              :key="f.value"
              size="sm"
              :label="`${f.label} · ${f.count}`"
              color="neutral"
              :variant="caseFilter === f.value ? 'solid' : 'outline'"
              :aria-pressed="caseFilter === f.value"
              class="rounded-full"
              @click="caseFilter = f.value"
            />
          </div>
          <p
            v-if="!shownGroups.length"
            class="text-sm text-muted"
          >
            {{ caseFilter === 'look' ? 'Nothing needs a look: every case was right.' : 'No case here.' }}
          </p>
          <AgentEvalCaseCard
            v-for="(g, i) in shownGroups"
            :key="`${runDetail.id}-${g.shown.id}`"
            :result="g.shown"
            :change="runDetail.regressions?.[g.index] ?? null"
            :baseline-output="runDetail.baseline_outputs?.[g.index] ?? null"
            :open="i === 0 && caseFilter !== 'all'"
          />
        </div>

        <!-- Runs of this suite, newest first: pick one to see it -->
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
