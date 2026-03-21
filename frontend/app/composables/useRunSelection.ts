import type { RatedRunItem } from '~/types/fine-tune'

export function useRunSelection(
  ratedRuns: Ref<RatedRunItem[]>,
  existingRunIdSet: Ref<Set<string>>
) {
  const selectedRunIds = ref<string[]>([])

  // Auto-select existing runs when dataset changes
  watch(existingRunIdSet, (ids) => {
    if (ids.size === 0) {
      selectedRunIds.value = []
      return
    }
    const existing = ratedRuns.value.filter(r => ids.has(r.id)).map(r => r.id)
    selectedRunIds.value = [...existing]
  })

  const selectedRunIdSet = computed(() => new Set(selectedRunIds.value))

  // Runs not yet in the dataset (only these will be submitted)
  const newRunIds = computed(() =>
    selectedRunIds.value.filter(id => !existingRunIdSet.value.has(id))
  )

  const selectableRuns = computed(() =>
    ratedRuns.value.filter(r => !existingRunIdSet.value.has(r.id))
  )

  const allSelected = computed(() =>
    selectableRuns.value.length > 0
    && selectableRuns.value.every(r => selectedRunIdSet.value.has(r.id))
  )

  const someSelected = computed(() =>
    selectableRuns.value.some(r => selectedRunIdSet.value.has(r.id))
    && !allSelected.value
  )

  function toggleAll(v: boolean | 'indeterminate') {
    const existingIds = [...existingRunIdSet.value].filter(id => ratedRuns.value.some(r => r.id === id))
    if (v === true) {
      selectedRunIds.value = [...existingIds, ...selectableRuns.value.map(r => r.id)]
    } else {
      selectedRunIds.value = [...existingIds]
    }
  }

  function toggleRun(runId: string, v: boolean | 'indeterminate') {
    if (v === true) {
      selectedRunIds.value.push(runId)
    } else {
      selectedRunIds.value = selectedRunIds.value.filter(id => id !== runId)
    }
  }

  return {
    selectedRunIds,
    selectedRunIdSet,
    newRunIds,
    allSelected,
    someSelected,
    toggleAll,
    toggleRun
  }
}
