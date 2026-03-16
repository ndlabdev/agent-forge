import { useActiveToolsQuery } from '~/queries/useTools'

/**
 * Reactive maps derived from the tools API.
 * Every component that needs tool labels or option lists
 * should use this composable instead of hardcoded AVAILABLE_TOOLS.
 */
export function useToolMaps() {
  const { data } = useActiveToolsQuery()

  const tools = computed(() => data.value?.data ?? [])

  const toolLabels = computed<Record<string, string>>(() => {
    const map: Record<string, string> = {}
    for (const t of tools.value) {
      map[t.name] = t.display_name
    }
    return map
  })

  const toolFilterOptions = computed(() =>
    tools.value.map(t => ({
      label: t.display_name,
      value: t.name,
    })),
  )

  const builtInTools = computed(() =>
    tools.value.filter(t => !t.is_custom),
  )

  const customTools = computed(() =>
    tools.value.filter(t => t.is_custom),
  )

  const toolFormItems = computed(() => {
    const items = builtInTools.value.map(t => ({
      label: t.display_name,
      description: t.description,
      value: t.name,
    }))

    if (customTools.value.length > 0) {
      items.push(
        ...customTools.value.map(t => ({
          label: `${t.display_name} (Custom)`,
          description: t.description,
          value: t.name,
        })),
      )
    }

    return items
  })

  return {
    tools,
    toolLabels,
    toolFilterOptions,
    toolFormItems,
    builtInTools,
    customTools,
  }
}
