<script setup lang="ts">
/** Runs per day as small stacked bars — succeeded / failed — for a number's
 * trend (the Dashboard's figures). Described in words for screen readers. */
const props = defineProps<{
  daily: { date: string, succeeded: number, failed: number, other: number }[]
}>()

const H = 48
const bars = computed(() => {
  const n = props.daily.length
  const gap = n > 14 ? 1 : 3
  const w = Math.max(2, Math.floor((168 - gap * (n - 1)) / Math.max(n, 1)))
  const max = Math.max(1, ...props.daily.map(d => d.succeeded + d.failed + d.other))
  return props.daily.map((d, i) => {
    // At least 1px for a day with any: a quiet day shouldn't look empty.
    const px = (n: number) => (n ? Math.max(1, Math.round(n / max * H)) : 0)
    const ok = px(d.succeeded + d.other)
    const bad = px(d.failed)
    const x = i * (w + gap)
    return {
      key: d.date,
      x,
      w,
      ok: { y: H - ok, h: ok },
      bad: { y: H - ok - bad, h: bad },
      // A day with no runs still shows where it is.
      empty: ok + bad === 0
    }
  })
})
const width = computed(() => {
  const last = bars.value.at(-1)
  return last ? last.x + last.w : 0
})
const label = computed(() => {
  const totals = props.daily.map(d => d.succeeded + d.failed + d.other)
  const first = props.daily[0]
  const last = props.daily.at(-1)
  return first && last
    ? `Runs per day, ${formatDay(first.date)} to ${formatDay(last.date)}: ${totals.join(', ')}`
    : 'No runs'
})
</script>

<template>
  <svg
    :viewBox="`0 0 ${width} ${H}`"
    :width="width"
    :height="H"
    role="img"
    :aria-label="label"
    class="shrink-0 max-w-full"
  >
    <g
      v-for="b in bars"
      :key="b.key"
    >
      <rect
        v-if="b.empty"
        :x="b.x"
        :y="H - 1"
        :width="b.w"
        height="1"
        class="fill-(--ui-border-accented)"
      />
      <rect
        v-if="b.ok.h"
        :x="b.x"
        :y="b.ok.y"
        :width="b.w"
        :height="b.ok.h"
        rx="1"
        fill="#059669"
      />
      <rect
        v-if="b.bad.h"
        :x="b.x"
        :y="b.bad.y"
        :width="b.w"
        :height="b.bad.h"
        rx="1"
        fill="#dc2626"
      />
    </g>
  </svg>
</template>
