<script setup lang="ts">
import { CurveType } from '@unovis/ts'
import type { DailyCostItem, AnalyticsPeriod } from '~/types/analytics'

const props = defineProps<{
  daily: DailyCostItem[]
  totalTokens: number
  period: AnalyticsPeriod
  loading: boolean
}>()

const chartData = computed(() =>
  props.daily.map(d => ({
    date: formatShortDate(d.date),
    Tokens: d.total_tokens
  }))
)

const categories = { Tokens: { name: 'Tokens', color: '#a78bfa' } }

const hasData = computed(() => props.totalTokens > 0)
</script>

<template>
  <div class="rounded-xl border border-default bg-default">
    <div class="flex items-center justify-between px-5 pt-5">
      <div>
        <h3 class="text-sm font-semibold">
          Token Usage
        </h3>
        <p class="text-xs text-muted mt-0.5">
          Daily token consumption
        </p>
      </div>
      <div
        v-if="!loading && hasData"
        class="text-right"
      >
        <p class="text-lg font-bold tabular-nums">
          {{ formatNumber(totalTokens) }}
        </p>
        <p class="text-xs text-muted">
          total tokens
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
            name="i-lucide-cpu"
            class="w-6 h-6 text-muted"
          />
        </div>
        <p class="text-sm text-muted">
          No token usage in this period
        </p>
      </div>

      <AreaChart
        v-else
        :data="chartData"
        :categories="categories"
        :y-axis="['Tokens']"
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
