<script setup lang="ts">
/** Runs per day: succeeded / failed / cancelled or not finished (the last
 * only when there are any). An agent's Monitoring tab. */
const props = withDefaults(defineProps<{
  daily: { date: string, succeeded: number, failed: number, other: number }[]
  height?: number
}>(), { height: 200 })

const series = computed(() => [
  { key: 'succeeded', name: 'Succeeded', color: '#059669' },
  { key: 'failed', name: 'Failed', color: '#dc2626' },
  ...(props.daily.some(d => d.other > 0) ? [{ key: 'other', name: 'Cancelled or not finished', color: '#64748b' }] : [])
])
</script>

<template>
  <ChartDailyBars
    :daily="daily"
    :series="series"
    :height="height"
  />
</template>
