<script setup lang="ts">
import { CurveType } from '@unovis/ts'
import type { AnalyticsPeriod } from '~/types/analytics'
import { useAgentAnalyticsQuery } from '~/queries/useAnalytics'

const { modelLabels } = useAIModelMaps()

const props = defineProps<{ agentId: string }>()

const period = ref<AnalyticsPeriod>(30)

const { data, isLoading } = useAgentAnalyticsQuery(
  computed(() => props.agentId),
  period
)
const analytics = computed(() => data.value?.data)

const periodOptions: { label: string, value: AnalyticsPeriod }[] = [
  { label: '7D', value: 7 },
  { label: '30D', value: 30 },
  { label: '90D', value: 90 }
]

const statCards = computed(() => {
  if (!analytics.value) return []
  return [
    { label: 'Total Runs', value: String(analytics.value.total_runs), icon: 'i-lucide-play-circle' },
    { label: 'Success Rate', value: formatPercentage(analytics.value.success_rate), icon: 'i-lucide-check-circle' },
    { label: 'Avg Duration', value: formatDuration(analytics.value.avg_duration_ms), icon: 'i-lucide-timer' },
    { label: 'Total Cost', value: formatCost(analytics.value.total_cost), icon: 'i-lucide-dollar-sign' }
  ]
})

const runsChartData = computed(() =>
  (analytics.value?.daily_runs ?? []).map(d => ({
    date: formatShortDate(d.date),
    Runs: d.run_count
  }))
)

const successChartData = computed(() =>
  (analytics.value?.daily_success_rate ?? []).map(d => ({
    'date': formatShortDate(d.date),
    'Success Rate': Math.round(d.value * 100)
  }))
)

const costChartData = computed(() =>
  (analytics.value?.daily_cost ?? []).map(d => ({
    date: formatShortDate(d.date),
    Cost: Number(d.value.toFixed(4))
  }))
)

const hasData = computed(() => (analytics.value?.total_runs ?? 0) > 0)
</script>

<template>
  <div class="space-y-5 pb-2">
    <!-- Period toggle -->
    <div class="flex items-center justify-between">
      <p class="text-sm text-toned">
        Performance metrics for this agent ·
        <NuxtLink
          :to="{ path: '/runs', query: { agent: agentId } }"
          class="underline underline-offset-2"
        >all its runs</NuxtLink>
      </p>
      <div class="flex items-center gap-0.5 rounded-lg bg-gray-100 dark:bg-gray-800 p-0.5">
        <UButton
          v-for="opt in periodOptions"
          :key="opt.value"
          size="xs"
          :label="opt.label"
          :color="period === opt.value ? 'neutral' : 'neutral'"
          :variant="period === opt.value ? 'solid' : 'ghost'"
          @click="period = opt.value"
        />
      </div>
    </div>

    <!-- Loading -->
    <div
      v-if="isLoading"
      class="space-y-4"
    >
      <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <USkeleton
          v-for="i in 4"
          :key="i"
          class="h-16 rounded-xl"
        />
      </div>
      <USkeleton class="h-[200px] rounded-xl" />
    </div>

    <!-- No data -->
    <div
      v-else-if="!hasData"
      class="py-8 flex flex-col items-center justify-center gap-3"
    >
      <div class="flex items-center justify-center w-12 h-12 rounded-xl bg-gray-100 dark:bg-gray-800">
        <UIcon
          name="i-lucide-bar-chart-3"
          class="w-6 h-6 text-muted"
        />
      </div>
      <p class="text-sm text-muted">
        No runs in the last {{ period }} days
      </p>
    </div>

    <template v-else>
      <!-- Stats row -->
      <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div
          v-for="stat in statCards"
          :key="stat.label"
          class="rounded-xl border border-gray-100 dark:border-gray-800 bg-gray-50 dark:bg-gray-800/30 p-3"
        >
          <div class="flex items-center gap-1.5 mb-1">
            <UIcon
              :name="stat.icon"
              class="w-3.5 h-3.5 text-muted"
            />
            <span class="text-xs text-muted">{{ stat.label }}</span>
          </div>
          <p class="text-lg font-bold tabular-nums">
            {{ stat.value }}
          </p>
        </div>
      </div>

      <!-- Charts -->
      <div class="grid grid-cols-1 gap-4">
        <!-- Runs per day -->
        <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4">
          <p class="text-xs font-semibold mb-3">
            Runs per Day
          </p>
          <AreaChart
            :data="runsChartData"
            :categories="{ Runs: { name: 'Runs', color: '#818cf8' } }"
            :y-axis="['Runs']"
            x-axis="date"
            :height="180"
            hide-legend
            y-grid-line
            :x-num-ticks="period === 7 ? 7 : 6"
            :duration="600"
            :curve-type="CurveType.MonotoneX"
          />
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <!-- Success rate trend -->
          <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4">
            <p class="text-xs font-semibold mb-3">
              Success Rate (%)
            </p>
            <AreaChart
              :data="successChartData"
              :categories="{ 'Success Rate': { name: 'Success Rate', color: '#34d399' } }"
              :y-axis="['Success Rate']"
              x-axis="date"
              :height="160"
              hide-legend
              y-grid-line
              :x-num-ticks="period === 7 ? 7 : 5"
              :duration="600"
              :curve-type="CurveType.MonotoneX"
            />
          </div>

          <!-- Cost trend -->
          <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4">
            <p class="text-xs font-semibold mb-3">
              Daily Cost ($)
            </p>
            <AreaChart
              :data="costChartData"
              :categories="{ Cost: { name: 'Cost', color: '#fbbf24' } }"
              :y-axis="['Cost']"
              x-axis="date"
              :height="160"
              hide-legend
              y-grid-line
              :x-num-ticks="period === 7 ? 7 : 5"
              :duration="600"
              :curve-type="CurveType.MonotoneX"
            />
          </div>
        </div>
      </div>

      <!-- Model usage donut -->
      <div
        v-if="analytics!.model_usage.length > 0"
        class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4"
      >
        <p class="text-xs font-semibold mb-3">
          Model Usage
        </p>
        <div class="flex items-center gap-6 flex-wrap">
          <div
            v-for="m in analytics!.model_usage"
            :key="m.model"
            class="flex items-center gap-2"
          >
            <UIcon
              name="i-lucide-cpu"
              class="w-3.5 h-3.5 text-muted"
            />
            <span class="text-sm font-medium">{{ modelLabels[m.model] ?? m.model }}</span>
            <span class="text-xs text-muted">{{ m.run_count }} runs</span>
          </div>
        </div>
      </div>

      <!-- Recent errors -->
      <div
        v-if="analytics!.recent_errors.length > 0"
        class="rounded-xl border border-red-200 dark:border-red-900/50 bg-red-50/50 dark:bg-red-950/20 p-4"
      >
        <p class="text-xs font-semibold text-red-700 dark:text-red-400 mb-3">
          Recent Errors
        </p>
        <div class="space-y-2">
          <NuxtLink
            v-for="err in analytics!.recent_errors"
            :key="err.run_id"
            :to="`/runs/${err.run_id}`"
            class="flex items-start gap-2 rounded-lg px-3 py-2 bg-white dark:bg-gray-900 hover:bg-gray-50 dark:hover:bg-gray-800 transition-colors"
          >
            <UBadge
              size="xs"
              color="error"
              variant="subtle"
              class="shrink-0 mt-0.5"
            >
              {{ err.error_category }}
            </UBadge>
            <p class="text-xs text-muted line-clamp-1 flex-1">{{ err.error_message }}</p>
            <span class="text-[11px] text-muted shrink-0">{{ formatTimeAgo(err.created_at) }}</span>
          </NuxtLink>
        </div>
      </div>
    </template>
  </div>
</template>
