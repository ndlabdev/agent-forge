<script setup lang="ts">
import { useCaseFromRunMutation, useEvalSuitesQuery } from '~/queries/useEvals'
import { getErrorMessage } from '~/utils/error'

// "Add to test suite": this run's question becomes a case, its answer the
// reference a judge compares later answers with.
const props = defineProps<{ runId: string, agentId: string }>()

const toast = useToast()
const { data } = useEvalSuitesQuery(() => props.agentId)
const add = useCaseFromRunMutation(() => props.agentId)
const added = ref<string | null>(null)

async function addTo(target: { suite_id?: string, suite_name?: string }, label: string) {
  try {
    await add.mutateAsync({ run_id: props.runId, ...target })
    added.value = label
    toast.add({ title: `Added to ${label}`, description: 'Check the case in the agent\'s Evals tab.', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Could not add it', description: getErrorMessage(err), color: 'error' })
  }
}

const items = computed(() => [
  [
    ...(data.value?.data ?? []).map(s => ({
      label: `${s.name} (${s.cases.length})`,
      disabled: s.cases.length >= 50,
      onSelect: () => addTo({ suite_id: s.id }, s.name)
    })),
    { label: 'New suite: "From runs"', icon: 'i-lucide-plus', onSelect: () => addTo({ suite_name: 'From runs' }, 'From runs') }
  ]
])
</script>

<template>
  <UDropdownMenu :items="items">
    <UButton
      :icon="added ? 'i-lucide-check' : 'i-lucide-clipboard-plus'"
      size="xs"
      variant="soft"
      :color="added ? 'success' : 'neutral'"
      :loading="add.isPending.value"
      data-testid="add-to-suite"
    >
      {{ added ? `In ${added}` : 'Add to test suite' }}
    </UButton>
  </UDropdownMenu>
</template>
