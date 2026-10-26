<script setup lang="ts">
/** Runs per day, stacked: succeeded / failed / cancelled or not finished —
 * dated on its axis, described in words for screen readers. An agent's
 * Monitoring tab and the Dashboard (docs/DASHBOARD_PLAN.md §7). */
const props = withDefaults(defineProps<{
  daily: { date: string, succeeded: number, failed: number, other: number }[]
  height?: number
}>(), { height: 200 })

// Status colours that hold 3:1 against the card in both themes.
const CATEGORIES = {
  succeeded: { name: 'Succeeded', color: '#059669' },
  failed: { name: 'Failed', color: '#dc2626' },
  other: { name: 'Cancelled or not finished', color: '#64748b' }
}
type Outcome = keyof typeof CATEGORIES

const rows = computed(() => props.daily.map(d => ({
  label: formatDay(d.date), succeeded: d.succeeded, failed: d.failed, other: d.other
})))
const keys = computed((): Outcome[] => rows.value.some(r => r.other > 0)
  ? ['succeeded', 'failed', 'other']
  : ['succeeded', 'failed'])
const categories = computed(() => Object.fromEntries(keys.value.map(k => [k, CATEGORIES[k]])))

const box = useTemplateRef<HTMLElement>('box')
const ticks = useDayTicks(() => rows.value.length, box, props.daily.length <= 7 ? 7 : 8)
const xLabel = (i: number) => (Number.isInteger(i) ? rows.value[i]?.label ?? '' : '')

// What the chart shows, in words.
const summary = computed(() => {
  const all = rows.value.reduce((n, r) => n + r.succeeded + r.failed + r.other, 0)
  const failed = rows.value.reduce((n, r) => n + r.failed, 0)
  const busiest = rows.value.reduce<{ label: string, n: number } | null>((best, r) => {
    const n = r.succeeded + r.failed + r.other
    return n > (best?.n ?? 0) ? { label: r.label, n } : best
  }, null)
  return `Runs per day over the last ${rows.value.length} days: ${all} in all, ${failed} failed.`
    + (busiest ? ` Busiest: ${busiest.label}, ${busiest.n} runs.` : '')
})
</script>

<template>
  <div
    ref="box"
    role="img"
    :aria-label="summary"
  >
    <BarChart
      :data="rows"
      :categories="categories"
      :y-axis="keys"
      :height="height"
      stacked
      :x-formatter="xLabel"
      :x-explicit-ticks="ticks"
      :y-num-ticks="4"
      :group-padding="0.15"
      :radius="2"
      y-grid-line
    />
  </div>
</template>
