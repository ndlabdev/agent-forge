/** Axes for a daily area chart (Analytics, admin growth): the day under each
 * point as "Oct 25", as many labels as fit; a value axis from 0 to a round
 * number, whole numbers for counts. Rows carry `date` (the label, first, so
 * the tooltip titles it) and the series' values. */
export function useDayAxis<T extends Record<string, unknown>>(
  rows: MaybeRefOrGetter<T[]>,
  keys: MaybeRefOrGetter<string[]>,
  el: Readonly<Ref<HTMLElement | null>>,
  { integer = true, stacked = false, format }: { integer?: boolean, stacked?: boolean, format?: (v: number) => string } = {}
) {
  const count = computed(() => toValue(rows).length)
  const ticks = useDayTicks(count, el, count.value <= 7 ? 7 : 8)
  const top = computed(() => {
    const ks = toValue(keys)
    const vals = toValue(rows).map(r => stacked
      ? ks.reduce((n, k) => n + (Number(r[k]) || 0), 0)
      : Math.max(0, ...ks.map(k => Number(r[k]) || 0)))
    return niceScale(Math.max(0, ...vals), { integer })
  })
  return reactive({
    x: (i: number) => (Number.isInteger(i) ? String(toValue(rows)[i]?.date ?? '') : ''),
    ticks,
    yDomain: computed((): [number, number] => [0, top.value.max]),
    yTicks: computed(() => top.value.ticks),
    y: (v: number) => (integer && !Number.isInteger(v) ? '' : format ? format(v) : formatNumber(v))
  })
}
