<script setup lang="ts">
import { useRunQuery, useExportRun, useRerunMutation } from '~/queries/useRuns'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const runId = route.params.id as string
const isLive = ref(false)

const { data: runData, isLoading, refetch } = useRunQuery(runId)
const run = computed(() => runData.value?.data)
const isActiveRun = computed(() => run.value?.status === 'pending' || run.value?.status === 'running')
const canExport = computed(() => run.value && !isActiveRun.value)

watchEffect(() => {
  isLive.value = !!isActiveRun.value
})

async function onStreamDone() {
  await refetch()
  isLive.value = false
}

const generatedFiles = computed(() =>
  (run.value?.attachments ?? []).filter(a => a.source !== 'upload')
)

const { exportRun } = useExportRun()
const toast = useToast()
const exporting = ref(false)

const canRerun = computed(() =>
  run.value && (run.value.status === 'error' || run.value.status === 'timeout')
)
const rerunMutation = useRerunMutation()

async function onRerun() {
  try {
    const result = await rerunMutation.mutateAsync(runId)
    toast.add({ title: 'Run restarted', color: 'success' })
    navigateTo(`/runs/${result.data.id}`)
  } catch (err: unknown) {
    toast.add({ title: 'Re-run failed', description: getErrorMessage(err), color: 'error' })
  }
}

async function onExport(format: 'markdown' | 'json') {
  exporting.value = true
  try {
    await exportRun(runId, format)
  } catch (err: unknown) {
    const msg = getErrorMessage(err, 'Failed to export run.')
    toast.add({ title: 'Error', description: msg, color: 'error' })
  } finally {
    exporting.value = false
  }
}

const exportItems = [
  [
    { label: 'Markdown (.md)', icon: 'i-lucide-file-text', onSelect: () => onExport('markdown') },
    { label: 'JSON (.json)', icon: 'i-lucide-braces', onSelect: () => onExport('json') }
  ]
]
</script>

<template>
  <UDashboardPanel id="run-detail">
    <template #header>
      <UDashboardNavbar title="Run Detail">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <div class="flex items-center gap-2">
            <UButton
              v-if="canRerun"
              icon="i-lucide-refresh-cw"
              color="primary"
              variant="outline"
              size="sm"
              :loading="rerunMutation.isPending.value"
              @click="onRerun"
            >
              Re-run
            </UButton>
            <UDropdownMenu
              v-if="canExport"
              :items="exportItems"
            >
              <UButton
                icon="i-lucide-download"
                color="neutral"
                variant="ghost"
                :loading="exporting"
              >
                Export
              </UButton>
            </UDropdownMenu>
            <UButton
              to="/runs"
              color="neutral"
              variant="ghost"
              icon="i-lucide-arrow-left"
            >
              Back to Runs
            </UButton>
          </div>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <!-- Loading -->
      <div
        v-if="isLoading"
        class="max-w-3xl space-y-4"
      >
        <USkeleton class="h-10 w-3/4 rounded-lg" />
        <USkeleton class="h-6 w-1/2 rounded-lg" />
        <USkeleton class="h-40 w-full rounded-xl" />
      </div>

      <div
        v-else-if="run"
        class="max-w-3xl space-y-6"
      >
        <RunDetailHeader :run="run" />

        <div
          v-if="!isActiveRun"
          class="flex items-center gap-2"
        >
          <span class="text-sm text-muted">Rate this run:</span>
          <RunRatingButton
            :run-id="runId"
            :current-rating="run.rating ?? null"
            :agent-id="run.agent_id"
          />
        </div>

        <RunLiveStream
          v-if="isLive"
          :run-id="runId"
          @done="onStreamDone"
        />

        <RunStepsCard
          v-if="!isLive && run.steps && run.steps.length > 0"
          :steps="run.steps"
        />

        <RunDelegationTree
          v-if="run.is_tree_node"
          :run-id="runId"
          :live="isActiveRun"
        />

        <RunGeneratedFiles
          v-if="generatedFiles.length"
          :run-id="runId"
          :files="generatedFiles"
        />

        <RunResultCard
          v-if="run.result"
          :result="run.result"
        />

        <RunErrorCard
          v-if="run.error_message"
          :error-message="run.error_message"
        />
      </div>
    </template>
  </UDashboardPanel>
</template>
