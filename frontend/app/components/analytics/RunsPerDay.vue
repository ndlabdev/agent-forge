<script setup lang="ts">
import type { DailyRunItem, AnalyticsPeriod } from '~/types/analytics'

const props = defineProps<{
  dailyRuns: DailyRunItem[]
  totalRuns: number
  period: AnalyticsPeriod
  loading: boolean
}>()

const areaChartData = computed(() =>
  props.dailyRuns.map(d => ({
    date: formatShortDate(d.date),
    runs: d.run_count
  }))
)

const areaCategories = { runs: { name: 'Runs', color: '#818cf8' } }

function tooltipTitle(d: Record<string, unknown>): string {
  return String(d.date ?? '')
}
</script>

<template>
  <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900">
    <div class="flex items-center justify-between px-5 pt-5">
      <div>
        <h3 class="text-sm font-semibold">
          Runs per Day
        </h3>
        <p class="text-xs text-muted mt-0.5">
          Daily run activity over the selected period
        </p>
      </div>
    </div>

    <div class="px-5 pb-5 pt-4">
      <div
        v-if="loading"
        class="h-[260px]"
      >
        <USkeleton class="h-full rounded-lg" />
      </div>

      <div
        v-else-if="totalRuns === 0"
        class="h-[260px] flex flex-col items-center justify-center gap-3"
      >
        <div class="flex items-center justify-center w-12 h-12 rounded-xl bg-gray-100 dark:bg-gray-800">
          <UIcon
            name="i-lucide-bar-chart-3"
            class="w-6 h-6 text-muted"
          />
        </div>
        <p class="text-sm text-muted">
          No runs in this period
        </p>
      </div>

      <AreaChart
        v-else
        :data="areaChartData"
        :categories="areaCategories"
        :y-axis="['runs']"
        x-axis="date"
        :height="260"
        hide-legend
        y-grid-line
        :x-num-ticks="period === 7 ? 7 : period === 30 ? 8 : 6"
        :duration="600"
        curve-type="monotoneX"
        :tooltip-title-formatter="tooltipTitle"
      />
    </div>
  </div>
</template>
