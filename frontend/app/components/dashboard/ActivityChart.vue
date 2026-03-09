<script setup lang="ts">
import { CurveType } from '@unovis/ts'
import type { DailyRunItem } from '~/types/analytics'

const props = defineProps<{
  dailyRuns: DailyRunItem[]
  loading: boolean
  error: boolean
}>()

const last7Days = computed(() => {
  const data = props.dailyRuns.slice(-7)
  return data.map(d => ({
    date: formatShortDate(d.date),
    runs: d.run_count
  }))
})

const categories = { runs: { name: 'Runs', color: '#818cf8' } }
</script>

<template>
  <div class="h-full flex flex-col rounded-xl border border-default bg-default">
    <div class="flex items-center justify-between px-5 py-4 border-b border-default">
      <h2 class="text-sm font-semibold">
        Activity (7 days)
      </h2>
      <UButton
        to="/analytics"
        variant="link"
        size="xs"
        trailing-icon="i-lucide-arrow-right"
      >
        Analytics
      </UButton>
    </div>

    <div class="flex-1 px-5 py-4">
      <div
        v-if="loading"
        class="h-45"
      >
        <USkeleton class="h-full rounded-lg" />
      </div>

      <div
        v-else-if="error"
        class="h-45 flex flex-col items-center justify-center"
      >
        <UIcon
          name="i-lucide-alert-triangle"
          class="size-8 text-red-400 mb-3"
        />
        <p class="text-sm text-muted">
          Failed to load chart data
        </p>
      </div>

      <div
        v-else-if="last7Days.length === 0"
        class="h-45 flex flex-col items-center justify-center"
      >
        <UIcon
          name="i-lucide-bar-chart-3"
          class="size-8 text-muted mb-3"
        />
        <p class="text-sm text-muted">
          No activity yet
        </p>
      </div>

      <AreaChart
        v-else
        :data="last7Days"
        :categories="categories"
        :y-axis="['runs']"
        x-axis="date"
        :height="180"
        hide-legend
        y-grid-line
        :x-num-ticks="7"
        :duration="600"
        :curve-type="CurveType.MonotoneX"
      />
    </div>
  </div>
</template>
