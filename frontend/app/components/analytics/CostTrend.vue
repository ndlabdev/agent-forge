<script setup lang="ts">
import { CurveType } from '@unovis/ts'
import type { DailyCostItem, AnalyticsPeriod } from '~/types/analytics'

const props = defineProps<{
  daily: DailyCostItem[]
  totalCost: number
  period: AnalyticsPeriod
  loading: boolean
}>()

const chartData = computed(() =>
  props.daily.map(d => ({
    date: formatShortDate(d.date),
    Cost: Number(d.total_cost.toFixed(4))
  }))
)

const categories = { Cost: { name: 'Cost ($)', color: '#34d399' } }

const hasData = computed(() => props.totalCost > 0)
</script>

<template>
  <div class="rounded-xl border border-default bg-default">
    <div class="flex items-center justify-between px-5 pt-5">
      <div>
        <h3 class="text-sm font-semibold">
          Cost Trend
        </h3>
        <p class="text-xs text-muted mt-0.5">
          Daily LLM cost over time
        </p>
      </div>
      <div
        v-if="!loading && hasData"
        class="text-right"
      >
        <p class="text-lg font-bold tabular-nums">
          {{ formatCost(totalCost) }}
        </p>
        <p class="text-xs text-muted">
          total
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
        v-else-if="!hasData"
        class="h-[260px] flex flex-col items-center justify-center gap-3"
      >
        <div class="flex items-center justify-center w-12 h-12 rounded-xl bg-muted/50">
          <UIcon
            name="i-lucide-dollar-sign"
            class="w-6 h-6 text-muted"
          />
        </div>
        <p class="text-sm text-muted">
          No cost data in this period
        </p>
      </div>

      <AreaChart
        v-else
        :data="chartData"
        :categories="categories"
        :y-axis="['Cost']"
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
