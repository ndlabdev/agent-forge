<script setup lang="ts">
import {
  useABTestsQuery, useDeleteABTestMutation,
  useStartABTestMutation, useCancelABTestMutation
} from '~/queries/useABTests'
import { useUserQuery } from '~/queries/useUser'

interface Props {
  agentId: string
}

const props = defineProps<Props>()
const agentId = toRef(props, 'agentId')

const toast = useToast()

// ── Tier gate ───────────────────────────────────────────────
const { data: userData } = useUserQuery()
const userTier = computed(() => userData.value?.data?.tier ?? 'free')
const tierBlocked = computed(() => userTier.value === 'free')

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
const showDeleteConfirm = ref(false)
const deleteTargetId = ref<string | null>(null)

// ── WebSocket for realtime updates ──────────────────────────
// Called once during setup; handles its own lifecycle via onUnmounted
const { connect: connectWebSocket } = useABTestWebSocket(agentId)

// Auto-connect WebSocket if there's a running test in the list
watch(tests, (list) => {
  const running = list.find(t => t.status === 'running')
  if (running) connectWebSocket(running.id)
}, { immediate: true })

// ── Event handlers ───────────────────────────────────────────
async function onStart(testId: string) {
  try {
    await startTest.mutateAsync(testId)
    toast.add({ title: 'A/B test started', color: 'success' })
    connectWebSocket(testId)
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

function askDelete(testId: string) {
  deleteTargetId.value = testId
  showDeleteConfirm.value = true
}

async function onConfirmDelete() {
  if (!deleteTargetId.value) return
  const testId = deleteTargetId.value
  try {
    await deleteTest.mutateAsync(testId)
    if (selectedTestId.value === testId) selectedTestId.value = undefined
    showDeleteConfirm.value = false
    toast.add({ title: 'A/B test deleted', color: 'success' })
  } catch (err: unknown) {
    toast.add({ title: 'Error', description: getErrorMessage(err, 'Failed to delete test.'), color: 'error' })
  }
}
</script>

<template>
  <!-- Tier gate: Pro+ required -->
  <div
    v-if="tierBlocked"
    class="flex flex-col items-center justify-center gap-3 rounded-xl border border-default bg-muted/20 p-8 text-center"
  >
    <UIcon
      name="i-lucide-lock"
      class="size-8 text-muted"
    />
    <div>
      <p class="text-sm font-semibold">
        Upgrade to Pro
      </p>
      <p class="text-xs text-muted mt-1">
        Run A/B tests to compare prompts and models side by side.
      </p>
    </div>
    <UButton
      to="/settings/billing"
      size="sm"
      color="primary"
    >
      View Plans
    </UButton>
  </div>

  <div
    v-else
    class="space-y-8"
  >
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
      @delete="askDelete"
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

    <CommonConfirmModal
      :open="showDeleteConfirm"
      title="Delete A/B test?"
      description="This will permanently delete the test and all its results. This action cannot be undone."
      confirm-label="Delete"
      confirm-color="error"
      :loading="deleteTest.isPending.value"
      @close="showDeleteConfirm = false"
      @confirm="onConfirmDelete"
      @after:leave="deleteTargetId = null"
    />
  </div>
</template>
