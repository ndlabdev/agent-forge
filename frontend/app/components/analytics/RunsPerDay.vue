<script setup lang="ts">
import type { DailyRunItem } from '~/types/analytics'

const props = defineProps<{
  dailyRuns: DailyRunItem[]
  totalRuns: number
  period: number
  loading: boolean
}>()

// One bar per day (ChartDailyBars): a day's total, not a curve between days.
const bars = computed(() => props.dailyRuns.map(d => ({ date: d.date, runs: d.run_count })))
const SERIES = [{ key: 'runs', name: 'Runs', color: '#6366f1' }]
</script>

<template>
  <div class="rounded-xl border border-default bg-default">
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
        <div class="flex items-center justify-center w-12 h-12 rounded-xl bg-muted/50">
          <UIcon
            name="i-lucide-bar-chart-3"
            class="w-6 h-6 text-muted"
          />
        </div>
        <p class="text-sm text-muted">
          No runs in this period
        </p>
      </div>
      <ChartDailyBars
        v-else
        :daily="bars"
        :series="SERIES"
        :height="260"
      />
    </div>
  </div>
</template>
