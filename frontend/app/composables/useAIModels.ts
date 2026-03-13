import { useAIModelsQuery } from '~/queries/useAIModels'

/**
 * Reactive maps derived from the ai_models API.
 * Every component that needs model labels, colors, icons, or option lists
 * should use this composable instead of hardcoded constants.
 */
export function useAIModelMaps() {
  const { data } = useAIModelsQuery()

  const models = computed(() => data.value?.data ?? [])

  const modelLabels = computed<Record<string, string>>(() => {
    const map: Record<string, string> = { auto: 'Auto' }
    for (const m of models.value) {
      map[m.model_id] = m.display_name
    }
    return map
  })

  const modelColors = computed<Record<string, string>>(() => {
    const map: Record<string, string> = {}
    for (const m of models.value) {
      map[m.model_id] = m.color
    }
    return map
  })

  const modelIcons = computed<Record<string, string>>(() => {
    const map: Record<string, string> = {}
    for (const m of models.value) {
      map[m.model_id] = m.icon
    }
    return map
  })

  const modelOptions = computed(() => [
    { label: 'Auto (smart router)', value: 'auto' },
    ...models.value.map(m => ({
      label: `${m.display_name} (${m.credit_cost} credit${m.credit_cost > 1 ? 's' : ''})`,
      value: m.model_id,
    })),
  ])

  const modelFilterOptions = computed(() =>
    models.value.map(m => ({
      label: m.display_name,
      value: m.model_id,
    })),
  )

  return {
    models,
    modelLabels,
    modelColors,
    modelIcons,
    modelOptions,
    modelFilterOptions,
  }
}
