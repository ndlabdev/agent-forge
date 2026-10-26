<script setup lang="ts">
import type { ReportData } from '~/types/analytics'

/** One chart for the period, by day: runs (succeeded / failed / other),
 * credits, failure rate or time worked. A day opens its runs. */
const props = defineProps<{ daily: ReportData['daily'] }>()
const emit = defineEmits<{ pick: [date: string] }>()

type Metric = 'runs' | 'credits' | 'failure' | 'time'
const metric = ref<Metric>('runs')
const TABS: { value: Metric, label: string }[] = [
  { value: 'runs', label: 'Runs' },
  { value: 'credits', label: 'Credits' },
  { value: 'failure', label: 'Failure rate' },
  { value: 'time', label: 'Time' }
]

const chart = computed(() => {
  const d = props.daily
  switch (metric.value) {
    case 'credits':
      return { daily: d.map(x => ({ date: x.date, credits: x.credits })), series: [{ key: 'credits', name: 'Credits', color: '#2563eb' }], integer: true, format: undefined }
    case 'failure':
      return {
        daily: d.map(x => ({ date: x.date, rate: x.failure_rate === null ? null : Math.round(100 * x.failure_rate) })),
        series: [{ key: 'rate', name: 'Failed (% of finished)', color: '#dc2626' }],
        integer: true,
        format: (v: number) => `${v}%`
      }
    case 'time': {
      // Minutes or seconds, so the axis steps on round numbers of them.
      const max = Math.max(0, ...d.map(x => x.median_ms ?? 0))
      const [unit, per] = max >= 120_000 ? ['min', 60_000] : ['s', 1000]
      return {
        daily: d.map(x => ({ date: x.date, t: x.median_ms === null ? null : Math.round(10 * x.median_ms / per) / 10 })),
        series: [{ key: 't', name: 'Typical time worked', color: '#7c3aed' }],
        integer: false,
        format: (v: number) => `${formatNumber(v)} ${unit}`
      }
    }
    default:
      return {
        daily: d,
        series: [
          { key: 'succeeded', name: 'Succeeded', color: '#059669' },
          { key: 'failed', name: 'Failed', color: '#dc2626' },
          ...(d.some(x => x.other > 0) ? [{ key: 'other', name: 'Cancelled or not finished', color: '#64748b' }] : [])
        ],
        integer: true,
        format: undefined
      }
  }
})
</script>

<template>
  <section
    class="rounded-xl border border-default bg-default px-4 sm:px-5 py-4"
    aria-labelledby="an-trend-title"
    data-testid="analytics-trend"
  >
    <div class="flex flex-wrap items-center justify-between gap-2 mb-3">
      <h2
        id="an-trend-title"
        class="text-sm font-semibold"
      >
        Per day
      </h2>
      <div
        role="group"
        aria-label="What the chart shows"
        class="flex flex-wrap gap-1"
      >
        <UButton
          v-for="t in TABS"
          :key="t.value"
          size="xs"
          color="neutral"
          :variant="metric === t.value ? 'solid' : 'outline'"
          :aria-pressed="metric === t.value"
          :label="t.label"
          @click="metric = t.value"
        />
      </div>
    </div>
    <ChartDailyBars
      :key="metric"
      :daily="chart.daily"
      :series="chart.series"
      :integer="chart.integer"
      :format="chart.format"
      :height="220"
      clickable
      @pick="emit('pick', $event)"
    />
    <p class="mt-1 text-xs text-toned">
      Click a day to see its runs.
    </p>
  </section>
</template>
