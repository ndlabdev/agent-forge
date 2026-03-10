<script setup lang="ts">
import { CurveType } from '@unovis/ts'
import type { DailyErrorItem, AnalyticsPeriod } from '~/types/analytics'

const props = defineProps<{
  daily: DailyErrorItem[]
  period: AnalyticsPeriod
  loading: boolean
}>()

const chartData = computed(() =>
  props.daily.map(d => ({
    'date': formatShortDate(d.date),
    'Error Rate': Math.round(d.error_rate * 100)
  }))
)

const categories = { 'Error Rate': { name: 'Error Rate', color: '#f87171' } }

const hasData = computed(() => props.daily.some(d => d.total_count > 0))
</script>

<template>
  <div class="rounded-xl border border-default bg-default">
    <div class="px-5 pt-5">
      <h3 class="text-sm font-semibold">
        Error Rate Trend
      </h3>
      <p class="text-xs text-muted mt-0.5">
        Daily error rate over time (%)
      </p>
    </div>

    <div class="px-5 pb-5 pt-4">
      <div
        v-if="loading"
        class="h-[260px]"
      >
        <USkeleton class="h-full rounded-lg" />
      </div>

      <div
        v-else-if="!hasData"
        class="h-[260px] flex flex-col items-center justify-center gap-3"
      >
        <div class="flex items-center justify-center w-12 h-12 rounded-xl bg-muted/50">
          <UIcon
            name="i-lucide-shield-check"
            class="w-6 h-6 text-muted"
          />
        </div>
        <p class="text-sm text-muted">
          No errors in this period
        </p>
      </div>

      <AreaChart
        v-else
        :data="chartData"
        :categories="categories"
        :y-axis="['Error Rate']"
        x-axis="date"
        :height="260"
        hide-legend
        y-grid-line
        :x-num-ticks="period === 7 ? 7 : period === 30 ? 8 : 6"
        :duration="600"
        :curve-type="CurveType.MonotoneX"
      />
    </div>
  </div>
</template>
