<script setup lang="ts">
import { useInfiniteScroll } from '@vueuse/core'
import { useAgentsQuery, useAgentQuery } from '~/queries/useAgents'

const props = defineProps<{
  placeholder?: string
  icon?: string
  class?: string
  /** Pass known label to avoid flash of raw ID while query loads */
  defaultLabel?: string
  /** Leave out agents that have steps of their own (a step can't run one). */
  singleStepOnly?: boolean
  /** Only one space's agents: 'personal', or an organization's id (backend /agents?space=). */
  space?: string
  /** Its name for screen readers, when no visible label names it. */
  ariaLabel?: string
}>()

const modelValue = defineModel<string>({ default: '' })
// fields: the fields of the agent's structured answer, when it has an output schema.
const emit = defineEmits<{ select: [id: string, name: string, fields: string[]] }>()

const searchTerm = ref('')
const debouncedSearch = refDebounced(searchTerm, 300)

const filters = computed(() => ({
  ...(debouncedSearch.value ? { search: debouncedSearch.value } : {}),
  ...(props.space ? { space: props.space } : {})
}))

const {
  data: agentsData,
  hasNextPage,
  fetchNextPage,
  isFetchingNextPage,
  isLoading
} = useAgentsQuery(filters)

// Fetch the currently selected agent to ensure its name is always available
const { data: selectedAgentData } = useAgentQuery(
  computed(() => modelValue.value),
  computed(() => !!modelValue.value)
)

const items = computed(() => {
  const agents = (agentsData.value?.pages.flatMap(p => p.data) ?? [])
    .filter(a => !props.singleStepOnly || !a.pipeline?.length)
  // As a step, an agent has nobody to ask: one that waits for its tools to be
  // approved can't be chosen (the server refuses it too).
  const agentItems = agents.map((a) => {
    const asks = !!props.singleStepOnly && !!a.approval_config?.enabled
    return { label: asks ? `${a.name} — asks for approval, can't be a step` : a.name, value: a.id, disabled: asks }
  })

  // Ensure the selected agent is always in the list
  if (modelValue.value && !agentItems.some(a => a.value === modelValue.value)) {
    const selected = selectedAgentData.value?.data
    if (selected) {
      agentItems.unshift({ label: selected.name, value: selected.id, disabled: false })
    } else if (props.defaultLabel) {
      // Use parent-provided label while query is loading
      agentItems.unshift({ label: props.defaultLabel, value: modelValue.value, disabled: false })
    }
  }

  return agentItems
})

// Expose name lookup for parent components
function getAgentName(id: string): string {
  return items.value.find(a => a.value === id)?.label ?? ''
}
defineExpose({ getAgentName })

function onUpdate(val: string) {
  modelValue.value = val
  const name = getAgentName(val)
  const agent = (agentsData.value?.pages.flatMap(p => p.data) ?? []).find(a => a.id === val)
    ?? selectedAgentData.value?.data
  const fields = Object.keys((agent?.output_schema as { properties?: Record<string, unknown> } | null)?.properties ?? {}).sort()
  if (name) emit('select', val, name, fields)
}

const selectMenu = useTemplateRef('selectMenu')

onMounted(() => {
  useInfiniteScroll(
    () => selectMenu.value?.viewportRef,
    () => {
      if (hasNextPage.value && !isFetchingNextPage.value) {
        fetchNextPage()
      }
    },
    { canLoadMore: () => hasNextPage.value === true && !isFetchingNextPage.value }
  )
})
</script>

<template>
  <USelectMenu
    ref="selectMenu"
    v-model:search-term="searchTerm"
    :model-value="modelValue"
    :items="items"
    :loading="isLoading || isFetchingNextPage"
    :placeholder="placeholder ?? 'Select an agent'"
    :icon="icon"
    value-key="value"
    :class="$props.class"
    :ui="{ placeholder: 'text-toned' }"
    :aria-label="ariaLabel"
    @update:model-value="onUpdate"
  />
</template>
