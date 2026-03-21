<script setup lang="ts">
import {
  useABTestsQuery, useDeleteABTestMutation,
  useStartABTestMutation, useCancelABTestMutation
} from '~/queries/useABTests'

interface Props {
  agentId: string
}

const props = defineProps<Props>()
const agentId = toRef(props, 'agentId')

const toast = useToast()

// ── Queries ──────────────────────────────────────────────────
const { data: testsData, isLoading } = useABTestsQuery(agentId)
const tests = computed(() => testsData.value?.data ?? [])

// ── Mutations ────────────────────────────────────────────────
const deleteTest = useDeleteABTestMutation(agentId)
const startTest = useStartABTestMutation(agentId)
const cancelTest = useCancelABTestMutation(agentId)

// ── Modal state ──────────────────────────────────────────────
const showCreate = ref(false)
const selectedTestId = ref<string | undefined>(undefined)

// ── Event handlers ───────────────────────────────────────────
async function onStart(testId: string) {
  try {
    await startTest.mutateAsync(testId)
    toast.add({ title: 'A/B test started', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to start test.'), color: 'error' })
  }
}

async function onCancel(testId: string) {
  try {
    await cancelTest.mutateAsync(testId)
    toast.add({ title: 'A/B test cancelled', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to cancel test.'), color: 'error' })
  }
}

async function onDelete(testId: string) {
  try {
    await deleteTest.mutateAsync(testId)
    if (selectedTestId.value === testId) selectedTestId.value = undefined
    toast.add({ title: 'A/B test deleted', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to delete test.'), color: 'error' })
  }
}
</script>

<template>
  <div class="space-y-8">
    <!-- Info banner -->
    <UAlert
      icon="i-lucide-split"
      color="info"
      title="Prompt A/B Testing"
      description="Compare different system prompts and models side-by-side on the same tasks. Create variants, define test tasks, and see which configuration performs best by cost, speed, and output quality."
    />

    <AgentAbTestTestsList
      :tests="tests"
      :loading="isLoading"
      :start-pending="startTest.isPending.value"
      :cancel-pending="cancelTest.isPending.value"
      :delete-pending="deleteTest.isPending.value"
      @create="showCreate = true"
      @start="onStart"
      @cancel="onCancel"
      @delete="onDelete"
      @view="selectedTestId = $event"
    />

    <AgentAbTestResultsView
      v-if="selectedTestId"
      :agent-id="agentId"
      :test-id="selectedTestId"
      @close="selectedTestId = undefined"
    />

    <AgentAbTestCreateModal
      v-model:open="showCreate"
      :agent-id="agentId"
    />
  </div>
</template>
