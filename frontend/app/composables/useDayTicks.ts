/** Which days of a daily chart get a label: as many as fit — about one per
 * 80px of *el* — at most *max*, always ending on the last (today). */
export function useDayTicks(count: MaybeRefOrGetter<number>, el: Readonly<Ref<HTMLElement | null>>, max = 8) {
  const { width } = useElementSize(el)
  return computed(() => {
    const n = toValue(count)
    const fit = Math.max(2, Math.floor((width.value || 640) / 80))
    const step = Math.max(1, Math.ceil(n / Math.min(fit, max)))
    return Array.from({ length: n }, (_, i) => i).filter(i => (n - 1 - i) % step === 0)
  })
}
