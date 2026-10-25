<script setup lang="ts">
import type { AnalyticsPeriod } from '~/types/analytics'
import { useAgentAnalyticsQuery } from '~/queries/useAnalytics'
import { getErrorMessage } from '~/utils/error'

/** How an agent's runs went over time (docs/AGENTS_UI_PLAN.md §9): its own
 * runs — the ones its Overview counts — with evals and runs as a step of
 * another agent counted apart. */
const props = defineProps<{ agentId: string }>()

const { modelLabels } = useAIModelMaps()
const period = ref<AnalyticsPeriod>(30)
const { data, isLoading, isError, error, refetch } = useAgentAnalyticsQuery(computed(() => props.agentId), period)
const a = computed(() => data.value?.data)

const PERIODS: { label: string, value: AnalyticsPeriod }[] = [
  { label: '7 days', value: 7 },
  { label: '30 days', value: 30 },
  { label: '90 days', value: 90 }
]

// "2026-10-25" is a day, not a UTC midnight: read it as a local date.
function day(d: string) {
  const [y, m, dd] = d.split('-').map(Number)
  return new Date(y!, m! - 1, dd!).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

const failedShare = computed(() => {
  const x = a.value
  return x && x.succeeded + x.failed ? Math.round(100 * x.failed / (x.succeeded + x.failed)) : 0
})
const apart = computed(() => {
  const x = a.value
  if (!x) return ''
  return [
    x.eval_runs ? `+${x.eval_runs} eval run${x.eval_runs === 1 ? '' : 's'}` : '',
    x.step_runs ? `ran ${x.step_runs} time${x.step_runs === 1 ? '' : 's'} as a step of another agent` : ''
  ].filter(Boolean).join(' · ')
})

// Status colours that hold 3:1 against the card in both themes.
const outcomeCategories = {
  succeeded: { name: 'Succeeded', color: '#059669' },
  failed: { name: 'Failed', color: '#dc2626' },
  other: { name: 'Cancelled or not finished', color: '#64748b' }
}
const rows = computed(() => (a.value?.daily ?? []).map(d => ({
  // No bar at all on a day that cost nothing (a 0 still draws a sliver).
  label: day(d.date), succeeded: d.succeeded, failed: d.failed, other: d.other, cost: d.cost || undefined
})))
const hasOther = computed(() => rows.value.some(r => r.other > 0))
type Outcome = keyof typeof outcomeCategories
const outcomeKeys = computed((): Outcome[] => hasOther.value ? ['succeeded', 'failed', 'other'] : ['succeeded', 'failed'])
const shownCategories = computed(() => Object.fromEntries(outcomeKeys.value.map(k => [k, outcomeCategories[k]])))
const xLabel = (i: number) => (Number.isInteger(i) ? rows.value[i]?.label ?? '' : '')
// As many day labels as fit: about one per 80px of chart.
const chartBox = useTemplateRef<HTMLElement>('chartBox')
const { width: chartWidth } = useElementSize(chartBox)
const xTicks = computed(() => {
  const n = rows.value.length
  const fit = Math.max(2, Math.floor((chartWidth.value || 640) / 80))
  const step = Math.max(1, Math.ceil(n / Math.min(fit, period.value === 7 ? 7 : 8)))
  return Array.from({ length: n }, (_, i) => i).filter(i => (n - 1 - i) % step === 0)
})
const hasCost = computed(() => rows.value.some(r => (r.cost ?? 0) > 0))

// What the chart shows, in words — for screen readers and as a check.
const busiest = computed(() => rows.value.reduce<{ label: string, n: number } | null>((best, r) => {
  const n = r.succeeded + r.failed + r.other
  return n > (best?.n ?? 0) ? { label: r.label, n } : best
}, null))
const chartSummary = computed(() => {
  const x = a.value
  if (!x) return ''
  return `Runs per day over the last ${x.period_days} days: ${x.total_runs} in all, ${x.failed} failed.`
    + (busiest.value ? ` Busiest: ${busiest.value.label}, ${busiest.value.n} runs.` : '')
})
</script>

<template>
  <div
    class="primary-aa space-y-5 pb-2"
    data-testid="agent-monitoring"
  >
    <div class="flex flex-wrap items-center justify-between gap-3">
      <p class="text-sm text-toned">
        <template v-if="a?.scope === 'yours'">
          Your runs of this agent
        </template>
        <template v-else>
          Everyone's runs of this agent
        </template>
        ·
        <NuxtLink
          :to="{ path: '/runs', query: { agent: agentId } }"
          class="underline underline-offset-2"
        >all its runs</NuxtLink>
      </p>
      <div
        role="group"
        aria-label="Period"
        class="flex items-center gap-0.5 rounded-lg bg-elevated p-0.5"
      >
        <UButton
          v-for="opt in PERIODS"
          :key="opt.value"
          size="xs"
          color="neutral"
          :label="opt.label"
          :variant="period === opt.value ? 'solid' : 'ghost'"
          :aria-pressed="period === opt.value"
          @click="period = opt.value"
        />
      </div>
    </div>

    <div
      v-if="isLoading"
      class="space-y-4"
      aria-busy="true"
    >
      <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <USkeleton
          v-for="i in 4"
          :key="i"
          class="h-20 rounded-xl"
        />
      </div>
      <USkeleton class="h-56 rounded-xl" />
    </div>

    <UAlert
      v-else-if="isError"
      color="error"
      variant="subtle"
      title="Couldn't load its runs"
      :description="getErrorMessage(error, '')"
      :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }]"
    />

    <UEmpty
      v-else-if="a && a.total_runs === 0"
      icon="i-lucide-chart-column"
      :title="`No runs in the last ${period} days`"
      :description="apart ? `Not counted here: ${apart}.` : 'Give it a task, or put it on a schedule.'"
      :actions="[
        { label: 'Run it', icon: 'i-lucide-play', to: `/agents/${agentId}#run` },
        ...(period < 90 ? [{ label: 'Last 90 days', color: 'neutral' as const, variant: 'outline' as const, onClick: () => { period = 90 } }] : [])
      ]"
    />

    <template v-else-if="a">
      <!-- The numbers -->
      <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div class="rounded-xl border border-default p-3">
          <p class="text-xs text-toned">
            Runs
          </p>
          <p class="text-lg font-semibold tabular-nums">
            {{ a.total_runs }}
          </p>
          <p class="text-xs text-toned">
            {{ a.succeeded }} succeeded
          </p>
        </div>
        <div class="rounded-xl border border-default p-3">
          <p class="text-xs text-toned">
            Failed
          </p>
          <p
            class="text-lg font-semibold tabular-nums"
            :class="a.failed ? 'text-error' : ''"
          >
            {{ a.failed }}
          </p>
          <p class="text-xs text-toned">
            {{ a.success_rate === null ? 'None finished yet' : `${failedShare}% of finished runs` }}
          </p>
        </div>
        <div class="rounded-xl border border-default p-3">
          <p class="text-xs text-toned">
            Typical time
          </p>
          <p class="text-lg font-semibold tabular-nums">
            {{ formatDuration(a.median_duration_ms) }}
          </p>
          <p
            v-if="a.p95_duration_ms"
            class="text-xs text-toned"
          >
            95% within {{ formatDuration(a.p95_duration_ms) }}
          </p>
        </div>
        <div class="rounded-xl border border-default p-3">
          <p class="text-xs text-toned">
            Cost
          </p>
          <p class="text-lg font-semibold tabular-nums">
            {{ formatCost(a.total_cost) }}
          </p>
          <p
            v-if="a.model_usage.length"
            class="text-xs text-toned truncate"
            :title="a.model_usage.map(m => `${modelLabels[m.model] ?? m.model}: ${m.run_count}`).join(', ')"
          >
            {{ a.model_usage.length === 1
              ? `on ${modelLabels[a.model_usage[0]!.model] ?? a.model_usage[0]!.model}`
              : `on ${a.model_usage.length} models` }}
          </p>
        </div>
      </div>
      <p
        v-if="apart"
        class="text-xs text-toned -mt-2"
      >
        Not counted above: {{ apart }}.
      </p>

      <!-- Runs per day -->
      <section
        class="rounded-xl border border-default p-4"
        aria-labelledby="mon-runs-title"
      >
        <h3
          id="mon-runs-title"
          class="text-sm font-semibold mb-3"
        >
          Runs per day
        </h3>
        <div
          ref="chartBox"
          role="img"
          :aria-label="chartSummary"
        >
          <BarChart
            :data="rows"
            :categories="shownCategories"
            :y-axis="outcomeKeys"
            :height="200"
            stacked
            :x-formatter="xLabel"
            :x-explicit-ticks="xTicks"
            :y-num-ticks="4"
            :group-padding="0.15"
            :radius="2"
            y-grid-line
          />
        </div>
      </section>

      <!-- Cost per day -->
      <section
        v-if="hasCost"
        class="rounded-xl border border-default p-4"
        aria-labelledby="mon-cost-title"
      >
        <h3
          id="mon-cost-title"
          class="text-sm font-semibold mb-3"
        >
          Cost per day
        </h3>
        <div
          role="img"
          :aria-label="`Cost per day over the last ${a.period_days} days: ${formatCost(a.total_cost)} in all.`"
        >
          <BarChart
            :data="rows"
            :categories="{ cost: { name: 'Cost ($)', color: '#d97706' } }"
            :y-axis="['cost']"
            :height="140"
            :x-formatter="xLabel"
            :x-explicit-ticks="xTicks"
            :y-formatter="(v: number) => formatCost(v)"
            :y-num-ticks="3"
            :group-padding="0.15"
            :radius="2"
            hide-legend
            y-grid-line
          />
        </div>
      </section>

      <!-- Recent errors -->
      <section
        v-if="a.recent_errors.length"
        class="space-y-2"
        aria-labelledby="mon-errors-title"
      >
        <div class="flex items-center justify-between gap-3">
          <h3
            id="mon-errors-title"
            class="text-sm font-semibold"
          >
            Recent errors
          </h3>
          <NuxtLink
            :to="{ path: '/runs', query: { agent: agentId, status: 'error' } }"
            class="text-xs underline underline-offset-2"
          >All failed runs</NuxtLink>
        </div>
        <ul class="divide-y divide-default rounded-xl border border-default">
          <li
            v-for="err in a.recent_errors"
            :key="err.run_id"
            class="p-3 text-sm flex flex-wrap items-baseline gap-x-3 gap-y-1"
          >
            <NuxtLink
              :to="`/runs/${err.run_id}`"
              class="underline underline-offset-2 text-toned shrink-0"
            >{{ formatTimeAgo(err.created_at) }}</NuxtLink>
            <UBadge
              color="neutral"
              variant="outline"
              size="sm"
              class="shrink-0"
              :label="err.error_category"
            />
            <span class="text-error min-w-0 wrap-break-word line-clamp-2">{{ err.error_message || 'Failed' }}</span>
          </li>
        </ul>
      </section>
    </template>
  </div>
</template>
