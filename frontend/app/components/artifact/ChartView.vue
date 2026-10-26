<script setup lang="ts">
import { CurveType } from '@unovis/ts'
import type { ChartSpec } from '~/types/artifact'

// Data only — nothing here executes. The server strips markup from labels;
// they are stripped again here because the chart library builds axis ticks as
// SVG markup (it keeps attributes of text tags, so `<tspan onmouseover=…>`
// would be live).
const props = defineProps<{ spec: ChartSpec }>()
const plain = (s: string) => String(s ?? '').replace(/[<>]/g, '')

const PALETTE = ['#6366f1', '#14b8a6', '#f59e0b', '#ef4444', '#8b5cf6', '#22c55e', '#ec4899', '#0ea5e9', '#a3a3a3', '#f97316']

// Series keys are s0, s1… so a label or series name can't collide with a field.
const keys = computed(() => props.spec.series.map((_, i) => `s${i}`))
const categories = computed(() => Object.fromEntries(
  props.spec.series.map((s, i) => [`s${i}`, { name: plain(s.name), color: PALETTE[i % PALETTE.length]! }])
))
const rows = computed(() => props.spec.labels.map((label, i) => {
  const row: Record<string, string | number> = { label: plain(label) }
  props.spec.series.forEach((s, j) => {
    row[`s${j}`] = s.values[i] ?? 0
  })
  return row
}))

// A stacked bar's tooltip gets the row, or a wrapper around it (the
// library's own tooltip then prints the raw row): find the row by its label.
function barRow(values: unknown): Record<string, string | number> | null {
  if (!values || typeof values !== 'object') return null
  const v = values as Record<string, unknown>
  if ('label' in v) return v as Record<string, string | number>
  const inner = Object.values(v).find(x => x && typeof x === 'object' && 'label' in (x as object))
  return (inner as Record<string, string | number> | undefined) ?? null
}

const unit = computed(() => props.spec.unit)
const fmt = (v: number) => {
  const n = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(v)
  return unit.value === '%' ? `${n}%` : n
}
// Ticks sit on the label indices; the tick text is parsed as SVG, so & is escaped.
const xLabel = (i: number) => (Number.isInteger(i) ? plain(props.spec.labels[i] ?? '').replace(/&/g, '&amp;') : '')
const xTicks = computed(() => {
  const n = props.spec.labels.length
  const step = Math.max(1, Math.ceil(n / 12))
  return Array.from({ length: n }, (_, i) => i).filter(i => i % step === 0)
})
// The unit is added unless the label already names it ("Revenue (USD bn)").
const yLabel = computed(() => {
  const label = plain(props.spec.y_label)
  const u = plain(unit.value)
  return u && u !== '%' && !label.includes(u) ? [label, `(${u})`].filter(Boolean).join(' ') : label
})
// Honest scales: the value axis starts at 0 (unless values are negative), so
// differences aren't exaggerated; lines are straight between measured points.
const yDomain = computed<[number, undefined]>(() => [Math.min(0, ...props.spec.series.flatMap(s => s.values)), undefined])

const donutCategories = computed(() => Object.fromEntries(
  props.spec.labels.map((l, i) => [`c${i}`, { name: `${plain(l)} — ${fmt(props.spec.series[0]?.values[i] ?? 0)}`, color: PALETTE[i % PALETTE.length]! }])
))
</script>

<template>
  <div>
    <DonutChart
      v-if="spec.kind === 'donut'"
      :data="spec.series[0]?.values ?? []"
      :categories="donutCategories"
      :height="260"
      :radius="0"
      :arc-width="40"
    />
    <BarChart
      v-else-if="spec.kind === 'bar'"
      :data="rows"
      :categories="categories"
      :y-axis="keys"
      :height="280"
      :stacked="spec.stacked"
      :x-formatter="xLabel"
      :y-formatter="fmt"
      :x-explicit-ticks="xTicks"
      :x-label="spec.x_label"
      :y-label="yLabel"
      :hide-legend="spec.series.length < 2"
      :group-padding="0.1"
      :radius="3"
      :y-num-ticks="5"
      y-grid-line
    >
      <template #tooltip="{ values }">
        <ChartTooltip
          v-if="barRow(values)"
          :title="String(barRow(values)!.label)"
          :rows="spec.series.map((s, j) => ({ name: plain(s.name), color: PALETTE[j % PALETTE.length]!, value: fmt(Number(barRow(values)![`s${j}`] ?? 0)) }))"
        />
      </template>
    </BarChart>
    <AreaChart
      v-else-if="spec.kind === 'area'"
      :data="rows"
      :categories="categories"
      :height="280"
      :x-formatter="xLabel"
      :y-formatter="fmt"
      :x-explicit-ticks="xTicks"
      :x-label="spec.x_label"
      :y-label="yLabel"
      :hide-legend="spec.series.length < 2"
      :curve-type="CurveType.Linear"
      :stacked="spec.stacked"
      :y-domain="yDomain"
      :y-num-ticks="5"
      y-grid-line
    />
    <AreaChart
      v-else
      hide-area
      :data="rows"
      :categories="categories"
      :height="280"
      :x-formatter="xLabel"
      :y-formatter="fmt"
      :x-explicit-ticks="xTicks"
      :x-label="spec.x_label"
      :y-label="yLabel"
      :hide-legend="spec.series.length < 2"
      :curve-type="CurveType.Linear"
      :y-domain="yDomain"
      :y-num-ticks="5"
      y-grid-line
    />
  </div>
</template>
