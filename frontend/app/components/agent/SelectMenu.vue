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
}>()

const modelValue = defineModel<string>({ default: '' })
const emit = defineEmits<{ select: [id: string, name: string] }>()

const searchTerm = ref('')
const debouncedSearch = refDebounced(searchTerm, 300)

const filters = computed(() => ({
  ...(debouncedSearch.value ? { search: debouncedSearch.value } : {})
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
  const agentItems = agents.map(a => ({ label: a.name, value: a.id }))

  // Ensure the selected agent is always in the list
  if (modelValue.value && !agentItems.some(a => a.value === modelValue.value)) {
    const selected = selectedAgentData.value?.data
    if (selected) {
      agentItems.unshift({ label: selected.name, value: selected.id })
    } else if (props.defaultLabel) {
      // Use parent-provided label while query is loading
      agentItems.unshift({ label: props.defaultLabel, value: modelValue.value })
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
  if (name) emit('select', val, name)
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
    @update:model-value="onUpdate"
  />
</template>
