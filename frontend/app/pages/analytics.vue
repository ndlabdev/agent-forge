<script setup lang="ts">
import type { CalendarDate } from '@internationalized/date'
import { DateFormatter, getLocalTimeZone, today as calToday } from '@internationalized/date'
import type { AnalyticsFilter, AnalyticsPeriod } from '~/types/analytics'
import { useAnalyticsOverviewQuery } from '~/queries/useAnalytics'

definePageMeta({ middleware: 'auth' })

// ── Filter state ────────────────────────────────────────────
const presetPeriod = ref<AnalyticsPeriod>(30)
const customRange = shallowRef<{ start: CalendarDate, end: CalendarDate } | null>(null)
const isCustom = computed(() => customRange.value !== null)

const filter = computed<AnalyticsFilter>(() => {
  if (customRange.value) {
    return {
      type: 'custom',
      range: {
        start: customRange.value.start.toString(),
        end: customRange.value.end.toString()
      }
    }
  }
  return { type: 'preset', period: presetPeriod.value }
})

function selectPreset(p: AnalyticsPeriod) {
  presetPeriod.value = p
  customRange.value = null
}

// ── Date range picker ───────────────────────────────────────
const df = new DateFormatter('en-US', { dateStyle: 'medium' })
const calendarRange = shallowRef({
  start: calToday(getLocalTimeZone()).subtract({ days: 29 }),
  end: calToday(getLocalTimeZone())
})
const datePickerOpen = ref(false)

function applyDateRange() {
  customRange.value = { ...calendarRange.value }
  datePickerOpen.value = false
}

const dateRangeLabel = computed(() => {
  if (!customRange.value) return ''
  const s = customRange.value.start.toDate(getLocalTimeZone())
  const e = customRange.value.end.toDate(getLocalTimeZone())
  return `${df.format(s)} – ${df.format(e)}`
})

// ── Queries ─────────────────────────────────────────────────
const queryClient = useQueryClient()
const { data, isLoading, isFetching } = useAnalyticsOverviewQuery(filter)
const overview = computed(() => data.value?.data)
const overviewReady = computed(() => !isLoading.value && !!data.value)
const hasData = computed(() => !isLoading.value && (overview.value?.total_runs ?? 0) > 0)

function refreshAll() {
  queryClient.invalidateQueries({ queryKey: ['analytics'] })
}

// ── Period label ────────────────────────────────────────────
const periodLabel = computed(() => {
  if (isCustom.value) return dateRangeLabel.value
  return `Last ${presetPeriod.value} days`
})

const periodDays = computed(() => overview.value?.period_days ?? presetPeriod.value)

// ── Comparison helpers ──────────────────────────────────────
function pctChange(current: number, previous: number): number | null {
  if (!previous) return current > 0 ? 100 : null
  return Math.round(((current - previous) / previous) * 100)
}

// ── Stat cards with comparison ──────────────────────────────
const periodOptions = Object.freeze([
  { label: '7D', value: 7 as AnalyticsPeriod },
  { label: '30D', value: 30 as AnalyticsPeriod },
  { label: '90D', value: 90 as AnalyticsPeriod }
])

const statCards = computed(() => {
  const prev = overview.value?.previous
  return [
    {
      label: 'Total Runs',
      value: overview.value?.total_runs ?? 0,
      icon: 'i-lucide-play-circle',
      color: 'blue' as const,
      change: prev ? pctChange(overview.value?.total_runs ?? 0, prev.total_runs) : null
    },
    {
      label: 'Tokens Used',
      value: formatNumber(overview.value?.total_tokens ?? 0),
      icon: 'i-lucide-cpu',
      color: 'violet' as const,
      change: prev ? pctChange(overview.value?.total_tokens ?? 0, prev.total_tokens) : null
    },
    {
      label: 'Credits Spent',
      value: overview.value?.total_credits_used ?? 0,
      icon: 'i-lucide-coins',
      color: 'amber' as const,
      change: prev ? pctChange(overview.value?.total_credits_used ?? 0, prev.total_credits_used) : null
    },
    {
      label: 'Avg Duration',
      value: formatDuration(overview.value?.avg_duration_ms ?? null),
      icon: 'i-lucide-timer',
      color: 'green' as const
    }
  ]
})

const successRate = computed(() => {
  if (!overview.value?.total_runs) return null
  const s = overview.value.status_counts?.success ?? 0
  return Math.round((s / overview.value.total_runs) * 100)
})

const prevSuccessRate = computed(() => {
  const prev = overview.value?.previous
  if (!prev?.total_runs) return null
  return Math.round((prev.success_count / prev.total_runs) * 100)
})

// ── CSV export ──────────────────────────────────────────────
function exportCsv() {
  if (!overview.value) return
  const o = overview.value
  const rows = [
    ['Metric', 'Value'],
    ['Period (days)', String(o.period_days)],
    ['Total Runs', String(o.total_runs)],
    ['Success', String(o.status_counts.success)],
    ['Error', String(o.status_counts.error)],
    ['Timeout', String(o.status_counts.timeout)],
    ['Total Tokens', String(o.total_tokens)],
    ['Total Cost', String(o.total_cost)],
    ['Credits Used', String(o.total_credits_used)],
    ['Avg Duration (ms)', String(o.avg_duration_ms ?? 'N/A')],
    [],
    ['Date', 'Runs'],
    ...o.daily_runs.map(d => [d.date, String(d.run_count)]),
    [],
    ['Model', 'Runs'],
    ...o.model_usage.map(m => [m.model, String(m.run_count)]),
    [],
    ['Agent', 'Runs', 'Success Rate'],
    ...o.top_agents.map(a => [a.agent_name, String(a.run_count), `${Math.round(a.success_rate * 100)}%`])
  ]
  const csv = rows.map(r => r.join(',')).join('\n')
  const blob = new Blob([csv], { type: 'text/csv' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `analytics-${periodLabel.value.replace(/\s+/g, '-')}.csv`
  a.click()
  URL.revokeObjectURL(url)
}
</script>

<template>
  <UDashboardPanel id="analytics">
    <template #header>
      <UDashboardNavbar title="Analytics">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <div class="flex items-center gap-2">
            <!-- Period presets -->
            <div class="flex items-center gap-0.5 rounded-lg border border-default p-0.5">
              <UButton
                v-for="opt in periodOptions"
                :key="opt.value"
                :label="opt.label"
                size="xs"
                :color="!isCustom && presetPeriod === opt.value ? 'primary' : 'neutral'"
                :variant="!isCustom && presetPeriod === opt.value ? 'soft' : 'ghost'"
                @click="selectPreset(opt.value)"
              />

              <!-- Custom date range -->
              <UPopover v-model:open="datePickerOpen">
                <UButton
                  icon="i-lucide-calendar"
                  size="xs"
                  :color="isCustom ? 'primary' : 'neutral'"
                  :variant="isCustom ? 'soft' : 'ghost'"
                  :label="isCustom ? dateRangeLabel : undefined"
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

            <!-- Actions -->
            <UButton
              icon="i-lucide-download"
              size="xs"
              color="neutral"
              variant="ghost"
              :disabled="!hasData"
              @click="exportCsv"
            />
            <UButton
              icon="i-lucide-refresh-cw"
              size="xs"
              color="neutral"
              variant="ghost"
              :class="{ 'animate-spin': isFetching }"
              @click="refreshAll"
            />
          </div>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <!-- Empty state -->
      <div
        v-if="!isLoading && !hasData"
        class="flex flex-col items-center justify-center py-24 gap-4"
      >
        <div class="flex items-center justify-center size-16 rounded-2xl bg-muted/50">
          <UIcon
            name="i-lucide-bar-chart-3"
            class="size-8 text-muted"
          />
        </div>
        <div class="text-center">
          <h2 class="text-lg font-semibold">
            No analytics data yet
          </h2>
          <p class="text-sm text-muted mt-1 max-w-sm">
            Run your first agent to start seeing analytics data here. Data will appear as your agents complete their tasks.
          </p>
        </div>
        <UButton
          to="/agents"
          label="Go to Agents"
          icon="i-lucide-bot"
          size="sm"
        />
      </div>

      <!-- Analytics content -->
      <div
        v-else
        class="space-y-6"
      >
        <!-- Overview header -->
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h1 class="text-xl font-semibold">
              Usage Overview
            </h1>
            <p class="text-sm text-muted mt-0.5">
              {{ periodLabel }} performance
            </p>
          </div>
          <div
            v-if="!isLoading && successRate !== null"
            class="flex items-center gap-2 rounded-lg border border-default bg-default px-4 py-2.5"
          >
            <div class="flex items-center justify-center size-8 rounded-lg bg-green-100 dark:bg-green-900/30">
              <UIcon
                name="i-lucide-trending-up"
                class="size-4 text-green-600 dark:text-green-400"
              />
            </div>
            <div>
              <p class="text-lg font-bold tabular-nums">
                {{ successRate }}%
              </p>
              <p class="text-xs text-muted">
                success rate
                <template v-if="prevSuccessRate !== null">
                  <span
                    class="ml-1"
                    :class="successRate! >= prevSuccessRate ? 'text-green-600 dark:text-green-400' : 'text-red-500 dark:text-red-400'"
                  >
                    ({{ successRate! >= prevSuccessRate ? '+' : '' }}{{ successRate! - prevSuccessRate }}%)
                  </span>
                </template>
              </p>
            </div>
          </div>
        </div>

        <!-- Stat Cards -->
        <div
          v-if="isLoading"
          class="grid grid-cols-2 sm:grid-cols-4 gap-3 sm:gap-4"
        >
          <USkeleton
            v-for="i in 4"
            :key="i"
            class="h-24 rounded-xl"
          />
        </div>
        <DashboardStatsGrid
          v-else
          :stats="statCards"
        />

        <!-- Runs per Day -->
        <AnalyticsRunsPerDay
          :daily-runs="overview?.daily_runs ?? []"
          :total-runs="overview?.total_runs ?? 0"
          :period="periodDays"
          :loading="isLoading"
        />

        <!-- Model Usage + Status Distribution -->
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-4 sm:gap-6">
          <AnalyticsModelUsage
            :items="overview?.model_usage ?? []"
            :loading="isLoading"
          />
          <AnalyticsStatusDistribution
            :status-counts="overview?.status_counts"
            :total-runs="overview?.total_runs ?? 0"
            :loading="isLoading"
          />
        </div>

        <!-- Top Agents -->
        <AnalyticsTopAgents
          :agents="overview?.top_agents ?? []"
          :loading="isLoading"
        />

        <!-- Below-fold sections (each owns its query, deferred until overview loads) -->
        <LazyAnalyticsErrorAnalysis
          :filter="filter"
          :enabled="overviewReady"
        />

        <LazyAnalyticsCostTokens
          :filter="filter"
          :enabled="overviewReady"
        />

        <LazyAnalyticsModelComparison
          :filter="filter"
          :enabled="overviewReady"
        />

        <LazyAnalyticsScheduledVsManual
          :filter="filter"
          :enabled="overviewReady"
        />
      </div>
    </template>
  </UDashboardPanel>
</template>
