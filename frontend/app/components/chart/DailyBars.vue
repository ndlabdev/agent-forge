<script setup lang="ts">
/** Bars per day, stacked when there are several series — the one daily bar
 * chart of the app (an agent's Monitoring tab; RunOutcomeChart):
 * - the day on the x axis ("Oct 25", read as a date, not a UTC midnight),
 *   as many labels as fit;
 * - a value axis that ends on a round number with its gridline, so no bar
 *   reaches past the last line (the library has no domain setting: an
 *   invisible top segment fills each day up to that number);
 * - whole numbers on a count axis;
 * - a tooltip that says the day and each series — the library's own one
 *   shows the raw row for stacked bars;
 * - described in words for screen readers. */
type Series = { key: string, name: string, color: string }

const props = withDefaults(defineProps<{
  /** A null value (a rate on a day with nothing to rate) draws no bar and reads "—". */
  daily: ({ date: string } & Record<string, number | string | null>)[]
  series: Series[]
  height?: number
  /** A value as text (tooltip, axis); counts by default. */
  format?: (v: number) => string
  integer?: boolean
  /** Screen-reader description; a summary of the totals by default. */
  label?: string
  /** A day can be clicked (see `pick`). */
  clickable?: boolean
}>(), { height: 200, format: undefined, integer: true, label: undefined, clickable: false })
// A day clicked (its date, YYYY-MM-DD): a way down to that day's runs.
const emit = defineEmits<{ pick: [date: string] }>()

const value = (row: Record<string, unknown>, key: string) => Number(row[key] ?? 0) || 0
const totals = computed(() => props.daily.map(d => props.series.reduce((n, s) => n + value(d, s.key), 0)))
const scale = computed(() => niceScale(Math.max(0, ...totals.value), { integer: props.integer }))

// "_room": the invisible rest of each day up to the scale's top.
const rows = computed(() => props.daily.map((d, i) => {
  const row: Record<string, number | string> = { label: formatDay(d.date), _date: d.date }
  for (const s of props.series) {
    row[s.key] = value(d, s.key)
    if (d[s.key] === null) row[`${s.key}__none`] = 1
  }
  row._room = scale.value.max - totals.value[i]!
  return row
}))
const keys = computed(() => [...props.series.map(s => s.key), '_room'])
const categories = computed(() => Object.fromEntries([
  ...props.series.map(s => [s.key, { name: s.name, color: s.color }]),
  ['_room', { name: '', color: 'transparent' }]
]))

const box = useTemplateRef<HTMLElement>('box')
const ticks = useDayTicks(() => rows.value.length, box, props.daily.length <= 7 ? 7 : 8)
const xLabel = (i: number) => (Number.isInteger(i) ? String(rows.value[i]?.label ?? '') : '')
const show = (v: number) => (props.format ? props.format(v) : formatNumber(v))
const yLabel = (v: number) => (props.integer && !Number.isInteger(v) ? '' : show(v))

// The library hands a stacked bar's tooltip either the row or a wrapper
// around it: find the row by its label.
function rowOf(values: unknown): Record<string, unknown> | null {
  if (!values || typeof values !== 'object') return null
  const v = values as Record<string, unknown>
  if ('label' in v) return v
  for (const inner of Object.values(v)) {
    if (inner && typeof inner === 'object' && 'label' in (inner as object)) return inner as Record<string, unknown>
  }
  return null
}
function tipRows(row: Record<string, unknown>) {
  return props.series.map(s => ({
    name: s.name, color: s.color, value: row[`${s.key}__none`] ? '—' : show(value(row, s.key))
  }))
}

const summary = computed(() => {
  if (props.label) return props.label
  const all = totals.value.reduce((a, b) => a + b, 0)
  const first = props.daily[0]
  const last = props.daily.at(-1)
  const per = props.series.map(s => `${props.daily.reduce((n, d) => n + value(d, s.key), 0)} ${s.name.toLowerCase()}`)
  return first && last
    ? `Per day, ${formatDay(first.date)} to ${formatDay(last.date)}: ${show(all)} in all${props.series.length > 1 ? ` (${per.join(', ')})` : ''}.`
    : 'No data'
})
</script>

<template>
  <div>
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
        hide-legend
        :x-formatter="xLabel"
        :x-explicit-ticks="ticks"
        :y-formatter="yLabel"
        :y-axis-config="{ tickValues: scale.ticks }"
        :group-padding="0.15"
        :radius="2"
        y-grid-line
        :class="clickable ? 'cursor-pointer' : ''"
        @click="(_e: MouseEvent, values?: unknown) => { const r = rowOf(values); if (r) emit('pick', String(r._date)) }"
      >
        <template #tooltip="{ values }">
          <ChartTooltip
            v-if="rowOf(values)"
            :title="String(rowOf(values)!.label)"
            :rows="tipRows(rowOf(values)!)"
          />
        </template>
      </BarChart>
    </div>
    <ul
      v-if="series.length > 1"
      class="mt-2 flex flex-wrap justify-center gap-x-4 gap-y-1 text-xs text-toned"
      aria-hidden="true"
    >
      <li
        v-for="s in series"
        :key="s.key"
        class="flex items-center gap-1.5"
      >
        <span
          class="size-2 rounded-full"
          :style="{ backgroundColor: s.color }"
        />{{ s.name }}
      </li>
    </ul>
  </div>
</template>
