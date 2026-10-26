<script setup lang="ts">
import type { CalendarDate } from '@internationalized/date'
import { DateFormatter, getLocalTimeZone, today as calToday } from '@internationalized/date'
import type { ReportFilter, ReportSource } from '~/types/analytics'
import { useAnalyticsReportQuery, useExportAnalytics, type AnalyticsReport } from '~/queries/useAnalytics'
import { getErrorMessage } from '~/utils/error'
import { RUN_REASON, RUN_SOURCE } from '~/utils/runs'

definePageMeta({ middleware: 'auth' })

// docs/ANALYTICS_PLAN.md (direction A): the period in four figures, one chart
// by day, and four tables whose every row opens its runs. The same runs,
// space and credits as the Dashboard; filters live in the URL.
const route = useRoute()
const router = useRouter()
const toast = useToast()
const { modelLabels } = useAIModelMaps()

const PERIODS = [7, 30, 90] as const
const SOURCES: ReportSource[] = ['manual', 'chat', 'schedule', 'batch', 'widget', 'webhook', 'api']
const isDay = (v: unknown): v is string => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v)

const filter = computed<ReportFilter>(() => {
  const q = route.query
  const period = Number(q.period)
  return {
    ...(isDay(q.start) && isDay(q.end) ? { start: q.start, end: q.end } : { period: (PERIODS as readonly number[]).includes(period) ? period as 7 | 30 | 90 : 30 }),
    ...(typeof q.agent === 'string' && q.agent ? { agent: q.agent.slice(0, 64) } : {}),
    ...(typeof q.source === 'string' && (SOURCES as string[]).includes(q.source) ? { source: q.source as ReportSource } : {})
  }
})
function setFilter(next: Partial<Record<'period' | 'start' | 'end' | 'agent' | 'source', string | undefined>>) {
  const q: Record<string, string> = {}
  for (const [k, v] of Object.entries({ ...route.query, ...next })) {
    if (typeof v === 'string' && v) q[k] = v
  }
  if (q.period === '30') delete q.period
  router.replace({ query: q })
}

const { data, isLoading, isError, error, refetch } = useAnalyticsReportQuery(filter)
const r = computed(() => data.value?.data)

// ── Date range ───────────────────────────────────────────────
const df = new DateFormatter('en-US', { dateStyle: 'medium' })
const calendarRange = shallowRef<{ start: CalendarDate, end: CalendarDate }>({
  start: calToday(getLocalTimeZone()).subtract({ days: 29 }),
  end: calToday(getLocalTimeZone())
})
const datePickerOpen = ref(false)
function applyDateRange() {
  setFilter({ start: calendarRange.value.start.toString(), end: calendarRange.value.end.toString(), period: undefined })
  datePickerOpen.value = false
}
const isCustom = computed(() => !!filter.value.start)
const rangeLabel = computed(() => {
  if (!r.value) return ''
  const d = (s: string) => {
    const [y, m, dd] = s.split('-').map(Number)
    return df.format(new Date(y!, m! - 1, dd!))
  }
  return `${d(r.value.range.start)} – ${d(r.value.range.end)}`
})

// ── Filters ─────────────────────────────────────────────────
// "all", not "": a select item can't have an empty value.
const sourceItems = [{ label: 'All sources', value: 'all' }, ...SOURCES.map(s => ({ label: RUN_SOURCE[s].label, value: s }))]
const agentName = computed(() => r.value?.by_agent.top.find(a => a.id === filter.value.agent)?.name)
const hasFilters = computed(() => !!(filter.value.agent || filter.value.source))

const whose = computed(() => {
  const s = r.value?.space
  if (!s) return ''
  return s.org_id ? (s.everyone ? `Everyone's runs in ${s.name}` : `Your runs in ${s.name}`) : 'Your runs of your own agents'
})

// ── Ways down to the runs (the Runs page's filters) ──────────
function runsTo(extra: Record<string, string | undefined> = {}) {
  const q: Record<string, string> = {}
  if (r.value) {
    q.from = r.value.range.start
    q.to = r.value.range.end
  }
  if (filter.value.agent) q.agent = filter.value.agent
  if (filter.value.source) q.source = filter.value.source
  for (const [k, v] of Object.entries(extra)) if (v) q[k] = v
  return { path: '/runs', query: q }
}
const href = (to: ReturnType<typeof runsTo>) => router.resolve(to).fullPath
function openDay(date: string) {
  router.push(runsTo({ from: date, to: date }))
}

const pct = (n: number, of: number) => (of ? `${Math.round(100 * n / of)}%` : '—')

const agentRows = computed(() => (r.value?.by_agent.top ?? []).map(a => ({
  key: a.id,
  label: a.name,
  to: href(runsTo({ agent: a.id })),
  cells: [{ text: formatNumber(a.runs) }, { text: formatNumber(a.failed), tone: a.failed ? 'error' as const : 'muted' as const }, { text: formatDuration(a.median_ms), tone: 'muted' as const }]
})))
const reasonRows = computed(() => (r.value?.by_reason ?? []).map(x => ({
  key: x.reason,
  label: RUN_REASON[x.reason]?.label ?? x.reason,
  hint: RUN_REASON[x.reason]?.hint,
  to: href(runsTo({ status: 'failed', reason: x.reason })),
  cells: [{ text: formatNumber(x.runs) }, { text: pct(x.runs, r.value!.kpis.failed), tone: 'muted' as const }]
})))
const sourceRows = computed(() => (r.value?.by_source ?? []).map(x => ({
  key: x.source,
  label: RUN_SOURCE[x.source]?.label ?? x.source,
  to: href(runsTo({ source: x.source })),
  cells: [{ text: formatNumber(x.runs) }, { text: formatNumber(x.failed), tone: x.failed ? 'error' as const : 'muted' as const }]
})))
const quietSources = computed(() => {
  const seen = new Set((r.value?.by_source ?? []).map(x => x.source))
  return SOURCES.filter(s => !seen.has(s)).map(s => RUN_SOURCE[s].label.toLowerCase())
})
const modelRows = computed(() => (r.value?.by_model ?? []).map(x => ({
  key: x.model,
  label: x.model === 'none' ? 'No model answered' : (modelLabels.value[x.model] ?? x.model),
  hint: x.model === 'none' ? 'Failed before a model replied' : undefined,
  to: href(runsTo(x.model === 'none' ? { status: 'failed' } : { model: x.model })),
  cells: [{ text: formatNumber(x.runs) }, { text: formatNumber(x.failed), tone: x.failed ? 'error' as const : 'muted' as const }, { text: x.provider_cost ? formatCost(x.provider_cost) : '$0', tone: 'muted' as const }]
})))

// ── CSV (the same numbers) ───────────────────────────────────
const { exportAnalytics } = useExportAnalytics()
const isExporting = ref(false)
async function runExport(report: AnalyticsReport) {
  if (isExporting.value) return
  isExporting.value = true
  try {
    await exportAnalytics(report, filter.value)
  } catch {
    toast.add({ title: 'Export failed', description: 'Could not generate the CSV. Try again.', color: 'error' })
  } finally {
    isExporting.value = false
  }
}
const exportItems = [[
  { label: 'Summary', icon: 'i-lucide-file-text', onSelect: () => runExport('summary') },
  { label: 'By agent', icon: 'i-lucide-bot', onSelect: () => runExport('cost_by_agent') },
  { label: 'Every run', icon: 'i-lucide-list', onSelect: () => runExport('runs') }
]]
</script>

<template>
  <UDashboardPanel id="analytics">
    <template #header>
      <UDashboardNavbar>
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #title>
          <div class="min-w-0">
            <h1 class="text-lg font-semibold leading-tight">
              Analytics
            </h1>
            <p class="text-xs text-toned truncate">
              {{ whose }}<template v-if="rangeLabel">
                · {{ rangeLabel }}
              </template>
            </p>
          </div>
        </template>
        <template #right>
          <SpaceSwitch
            v-if="r"
            :org-id="r.space.org_id"
            class="hidden md:flex"
            @switched="setFilter({ agent: undefined })"
          />
          <UDropdownMenu :items="exportItems">
            <UButton
              icon="i-lucide-download"
              size="sm"
              color="neutral"
              variant="outline"
              label="Export"
              :loading="isExporting"
              :disabled="!r?.kpis.runs"
            />
          </UDropdownMenu>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="primary-aa max-w-7xl w-full mx-auto space-y-5">
        <SpaceSwitch
          v-if="r"
          :org-id="r.space.org_id"
          class="md:hidden w-full max-w-none"
          @switched="setFilter({ agent: undefined })"
        />
        <div
          class="flex flex-wrap items-center gap-2"
          data-testid="analytics-filters"
        >
          <div
            role="group"
            aria-label="Period"
            class="flex items-center gap-0.5 rounded-lg bg-elevated p-0.5"
          >
            <UButton
              v-for="p in PERIODS"
              :key="p"
              size="xs"
              color="neutral"
              :label="`${p} days`"
              :variant="!isCustom && filter.period === p ? 'solid' : 'ghost'"
              :aria-pressed="!isCustom && filter.period === p"
              @click="setFilter({ period: String(p), start: undefined, end: undefined })"
            />
            <UPopover v-model:open="datePickerOpen">
              <UButton
                icon="i-lucide-calendar"
                size="xs"
                color="neutral"
                :variant="isCustom ? 'solid' : 'ghost'"
                :aria-pressed="isCustom"
                :label="isCustom ? rangeLabel : 'Custom…'"
              />
              <template #content>
                <div class="p-3 space-y-3">
                  <UCalendar
                    v-model="calendarRange"
                    range
                    :number-of-months="2"
                  />
                  <div class="flex justify-end gap-2">
                    <UButton
                      label="Cancel"
                      size="xs"
                      color="neutral"
                      variant="ghost"
                      @click="datePickerOpen = false"
                    />
                    <UButton
                      label="Apply"
                      size="xs"
                      @click="applyDateRange"
                    />
                  </div>
                </div>
              </template>
            </UPopover>
          </div>
          <AgentSelectMenu
            :model-value="filter.agent ?? ''"
            :default-label="agentName"
            :space="r?.space.org_id ?? 'personal'"
            placeholder="All agents"
            class="w-52"
            aria-label="Agent"
            @update:model-value="setFilter({ agent: $event || undefined })"
          />
          <USelect
            :model-value="filter.source ?? 'all'"
            :items="sourceItems"
            value-key="value"
            aria-label="Source"
            class="w-40"
            @update:model-value="setFilter({ source: $event === 'all' ? undefined : $event as string })"
          />
          <UButton
            v-if="hasFilters"
            size="xs"
            color="neutral"
            variant="link"
            icon="i-lucide-x"
            label="Clear filters"
            @click="setFilter({ agent: undefined, source: undefined })"
          />
        </div>

        <div
          v-if="isLoading"
          class="space-y-5"
          aria-busy="true"
        >
          <USkeleton class="h-32 rounded-xl" />
          <USkeleton class="h-72 rounded-xl" />
          <div class="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <USkeleton class="h-56 rounded-xl" />
            <USkeleton class="h-56 rounded-xl" />
          </div>
        </div>

        <UAlert
          v-else-if="isError || !r"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-x"
          title="Couldn't load the analytics"
          :description="getErrorMessage(error, '')"
          :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }]"
        />

        <UEmpty
          v-else-if="!r.kpis.runs"
          icon="i-lucide-chart-column"
          :title="hasFilters ? 'No runs match these filters' : 'No runs in this period'"
          :description="r.kpis.eval_runs ? `${r.kpis.eval_runs} eval runs aren't counted here.` : 'Run an agent, chat with one or put one on a schedule — its runs show here.'"
          :actions="hasFilters
            ? [{ label: 'Clear filters', color: 'neutral' as const, variant: 'outline' as const, onClick: () => setFilter({ agent: undefined, source: undefined }) }]
            : [{ label: 'Your agents', to: '/agents', icon: 'i-lucide-bot' }]"
        />

        <template v-else>
          <AnalyticsKpis
            :kpis="r.kpis"
            :days="r.range.days"
            :failed-to="href(runsTo({ status: 'failed' }))"
          />

          <AnalyticsTrend
            :daily="r.daily"
            @pick="openDay"
          />

          <div class="grid grid-cols-1 lg:grid-cols-2 gap-5 items-start">
            <AnalyticsBreakdown
              title="By agent"
              :count="r.by_agent.total"
              :columns="[{ label: 'Agent' }, { label: 'Runs', align: 'right' }, { label: 'Failed', align: 'right' }, { label: 'Typical time', align: 'right' }]"
              :rows="agentRows"
              empty="No agent ran."
              :more="r.by_agent.total > agentRows.length ? { text: `and ${r.by_agent.total - agentRows.length} more — all runs`, to: href(runsTo()) } : undefined"
              testid="analytics-by-agent"
            />
            <AnalyticsBreakdown
              title="Why runs failed"
              :count="r.kpis.failed"
              :columns="[{ label: 'Reason' }, { label: 'Runs', align: 'right' }, { label: 'Share', align: 'right' }]"
              :rows="reasonRows"
              empty="None failed."
              testid="analytics-by-reason"
            />
            <AnalyticsBreakdown
              title="Where runs came from"
              :columns="[{ label: 'Source' }, { label: 'Runs', align: 'right' }, { label: 'Failed', align: 'right' }]"
              :rows="sourceRows"
              empty="No runs."
              :more="quietSources.length && !filter.source ? { text: `None from: ${quietSources.join(', ')}`, to: '/agents' } : undefined"
              testid="analytics-by-source"
            />
            <AnalyticsBreakdown
              title="By model"
              :columns="[{ label: 'Model' }, { label: 'Runs', align: 'right' }, { label: 'Failed', align: 'right' }, { label: 'Provider cost', align: 'right' }]"
              :rows="modelRows"
              empty="No runs."
              testid="analytics-by-model"
            />
          </div>
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
