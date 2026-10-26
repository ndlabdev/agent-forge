/** Shared rules for the app's charts (one look, honest scales). */

/** A value axis that ends on a round number with a gridline: 13 → 0, 5, 10,
 * 15; 21 → 0 … 25. *integer*: counts — no 0.5 runs. At most *maxTicks* steps. */
export function niceScale(max: number, { maxTicks = 5, integer = true } = {}): { max: number, ticks: number[] } {
  if (!(max > 0)) return { max: 1, ticks: [0, 1] }
  const rough = max / maxTicks
  const pow = 10 ** Math.floor(Math.log10(rough))
  // Counts step by whole numbers: no 2.5 below 10 (it would round to 3).
  const steps = integer && pow < 10 ? [1, 2, 5, 10] : [1, 2, 2.5, 5, 10]
  let step = steps.map(m => m * pow).find(s => s >= rough) ?? 10 * pow
  if (integer) step = Math.max(1, Math.ceil(step))
  const top = Math.ceil(max / step) * step
  const ticks: number[] = []
  for (let v = 0; v <= top + step / 2; v += step) ticks.push(Number(v.toFixed(10)))
  return { max: top, ticks }
}

/** Tick labels for a count axis: whole numbers only. */
export function countTick(v: number): string {
  return Number.isInteger(v) ? formatNumber(v) : ''
}
