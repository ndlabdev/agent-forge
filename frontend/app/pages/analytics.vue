<script setup lang="ts">
import type { AnalyticsPeriod } from '~/types/analytics'
import {
  useAnalyticsOverviewQuery,
  useErrorTrendQuery,
  useCostTrendQuery,
  useModelComparisonQuery,
  useScheduledVsManualQuery
} from '~/queries/useAnalytics'

definePageMeta({ middleware: 'auth' })

const period = ref<AnalyticsPeriod>(30)

const { data, isLoading } = useAnalyticsOverviewQuery(period)
const overview = computed(() => data.value?.data)

const { data: errorData, isLoading: errorLoading } = useErrorTrendQuery(period)
const errorTrend = computed(() => errorData.value?.data)

const { data: costData, isLoading: costLoading } = useCostTrendQuery(period)
const costTrend = computed(() => costData.value?.data)

const { data: modelData, isLoading: modelLoading } = useModelComparisonQuery(period)
const modelComparison = computed(() => modelData.value?.data)

const { data: schedData, isLoading: schedLoading } = useScheduledVsManualQuery(period)
const schedVsManual = computed(() => schedData.value?.data)

const periodOptions: { label: string, value: AnalyticsPeriod }[] = [
  { label: '7D', value: 7 },
  { label: '30D', value: 30 },
  { label: '90D', value: 90 }
]

const statCards = computed(() => [
  {
    label: 'Total Runs',
    value: overview.value?.total_runs ?? 0,
    icon: 'i-lucide-play-circle',
    iconBg: 'bg-blue-100 dark:bg-blue-900/30',
    iconColor: 'text-blue-600 dark:text-blue-400'
  },
  {
    label: 'Tokens Used',
    value: formatNumber(overview.value?.total_tokens ?? 0),
    icon: 'i-lucide-cpu',
    iconBg: 'bg-violet-100 dark:bg-violet-900/30',
    iconColor: 'text-violet-600 dark:text-violet-400'
  },
  {
    label: 'Credits Spent',
    value: overview.value?.total_credits_used ?? 0,
    icon: 'i-lucide-coins',
    iconBg: 'bg-amber-100 dark:bg-amber-900/30',
    iconColor: 'text-amber-600 dark:text-amber-400'
  },
  {
    label: 'Avg Duration',
    value: formatDuration(overview.value?.avg_duration_ms ?? null),
    icon: 'i-lucide-timer',
    iconBg: 'bg-emerald-100 dark:bg-emerald-900/30',
    iconColor: 'text-emerald-600 dark:text-emerald-400'
  }
])

const successRate = computed(() => {
  if (!overview.value?.total_runs) return null
  const s = overview.value.status_counts?.success ?? 0
  return Math.round((s / overview.value.total_runs) * 100)
})
</script>

<template>
  <UDashboardPanel id="analytics">
    <template #header>
      <UDashboardNavbar title="Analytics">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <div class="flex items-center gap-0.5 rounded-lg bg-gray-100 dark:bg-gray-800 p-0.5">
            <button
              v-for="opt in periodOptions"
              :key="opt.value"
              class="px-3 py-1.5 text-xs font-semibold rounded-md transition-all cursor-pointer"
              :class="period === opt.value
                ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-sm'
                : 'text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-300'"
              @click="period = opt.value"
            >
              {{ opt.label }}
            </button>
          </div>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="max-w-5xl space-y-6 sm:space-y-8">
        <!-- Hero Banner -->
        <div class="relative overflow-hidden rounded-2xl bg-linear-to-br from-indigo-500 to-purple-600 dark:from-indigo-700 dark:to-purple-800 p-6 sm:p-8">
          <div class="absolute -top-10 -right-10 w-40 h-40 bg-white/10 rounded-full blur-2xl" />
          <div class="absolute bottom-0 left-1/3 w-32 h-32 bg-white/5 rounded-full blur-xl" />

          <div class="relative z-10 flex flex-col sm:flex-row sm:items-end justify-between gap-4">
            <div>
              <p class="text-sm font-medium text-white/70">
                Usage Overview
              </p>
              <div class="flex items-baseline gap-3 mt-2">
                <span class="text-4xl sm:text-5xl font-bold text-white tabular-nums">
                  {{ isLoading ? '\u2014' : overview?.total_runs ?? 0 }}
                </span>
                <span class="text-base sm:text-lg text-white/60">total runs</span>
              </div>
              <p class="text-sm text-white/50 mt-1">
                in the last {{ period }} days
              </p>
            </div>
            <div
              v-if="!isLoading && successRate !== null"
              class="flex items-center gap-3 bg-white/10 backdrop-blur-sm rounded-xl px-4 py-3"
            >
              <div class="flex items-center justify-center w-10 h-10 rounded-lg bg-white/20">
                <UIcon
                  name="i-lucide-trending-up"
                  class="w-5 h-5 text-white"
                />
              </div>
              <div>
                <p class="text-2xl font-bold text-white tabular-nums">
                  {{ successRate }}%
                </p>
                <p class="text-xs text-white/60">
                  success rate
                </p>
              </div>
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
            class="h-20 rounded-xl"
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
          :period="period"
          :loading="isLoading"
        />

        <!-- Two Column: Model Usage + Status -->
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

        <!-- Error Analysis -->
        <div class="pt-2">
          <h2 class="text-base font-semibold mb-4">Error Analysis</h2>
          <div class="grid grid-cols-1 lg:grid-cols-2 gap-4 sm:gap-6">
            <AnalyticsErrorTrend
              :daily="errorTrend?.daily ?? []"
              :period="period"
              :loading="errorLoading"
            />
            <AnalyticsErrorCategories
              :categories="errorTrend?.categories ?? []"
              :loading="errorLoading"
            />
          </div>
        </div>

        <!-- Cost & Tokens -->
        <div class="pt-2">
          <h2 class="text-base font-semibold mb-4">Cost & Tokens</h2>
          <div class="grid grid-cols-1 lg:grid-cols-2 gap-4 sm:gap-6">
            <AnalyticsCostTrend
              :daily="costTrend?.daily ?? []"
              :total-cost="costTrend?.total_cost ?? 0"
              :period="period"
              :loading="costLoading"
            />
            <AnalyticsTokenTrend
              :daily="costTrend?.daily ?? []"
              :total-tokens="costTrend?.total_tokens ?? 0"
              :period="period"
              :loading="costLoading"
            />
          </div>
        </div>

        <!-- Model Performance -->
        <div class="pt-2">
          <h2 class="text-base font-semibold mb-4">Model Performance</h2>
          <AnalyticsModelComparison
            :models="modelComparison?.models ?? []"
            :loading="modelLoading"
          />
        </div>

        <!-- Scheduled vs Manual -->
        <div v-if="schedVsManual && (schedVsManual.scheduled.run_count > 0 || schedVsManual.manual.run_count > 0)" class="pt-2">
          <h2 class="text-base font-semibold mb-4">Scheduled vs Manual</h2>
          <AnalyticsScheduledVsManual
            :scheduled="schedVsManual.scheduled"
            :manual="schedVsManual.manual"
            :loading="schedLoading"
          />
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
