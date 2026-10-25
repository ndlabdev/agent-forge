<script setup lang="ts">
import { useRunQuery, useExportRun, useRerunMutation } from '~/queries/useRuns'
import { useCreateExampleMutation } from '~/queries/useExamples'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const runId = route.params.id as string

const { data: runData, isLoading, refetch } = useRunQuery(runId)
const run = computed(() => runData.value?.data)
const status = computed(() => run.value?.status)
// Browser Agent actions recorded in the run's steps.
const browserSteps = computed(() => (run.value?.steps ?? [])
  .flatMap(s => s.tool_calls ?? [])
  .map(tc => tc.browser)
  .filter((b): b is NonNullable<typeof b> => !!b))
const isActiveRun = computed(() =>
  status.value === 'pending' || status.value === 'running' || status.value === 'waiting_approval'
)
const canExport = computed(() => run.value && !isActiveRun.value)

// Set right after an approval decision: the run is still 'waiting_approval'
// in the cached record until the resume task picks it up, but its events
// will arrive on the live stream.
const forceLive = ref(false)
const isLive = computed(() => forceLive.value || status.value === 'pending' || status.value === 'running')
const isWaiting = computed(() => status.value === 'waiting_approval' && !forceLive.value)

async function onStreamDone() {
  await refetch()
  forceLive.value = false
}

async function onStreamPaused() {
  forceLive.value = false
  await refetch()
}

function onApprovalDecided() {
  forceLive.value = true
  refetch()
}

const generatedFiles = computed(() =>
  (run.value?.attachments ?? []).filter(a => a.source !== 'upload')
)

const { exportRun } = useExportRun()
const toast = useToast()
const exporting = ref(false)

// Someone else's run (you manage its agent): you see it; rating, running it
// again or keeping it as an example stay theirs.
const isTheirs = computed(() => !!run.value?.run_by)
// Only a run you started at the top: a step's run, an eval's case or a widget
// visitor's question can't stand alone (docs/RUNS_UI_PLAN.md Q2).
const canRerun = computed(() =>
  run.value && !isTheirs.value && (run.value.status === 'error' || run.value.status === 'timeout')
  && !run.value.parent_run_id && !['eval', 'widget'].includes(run.value.origin ?? '')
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

// Learned Examples: a successful run can become a few-shot example the agent
// follows on similar tasks.
const createExample = useCreateExampleMutation()
const savedAsExample = ref(false)

async function onUseAsExample() {
  if (!run.value) return
  try {
    await createExample.mutateAsync({ agentId: run.value.agent_id, runId })
    savedAsExample.value = true
    toast.add({
      title: 'Saved as example',
      description: 'The agent will follow this approach on similar tasks.',
      color: 'success'
    })
  } catch (err: unknown) {
    if (getErrorCode(err) === 'EXAMPLE_EXISTS') {
      savedAsExample.value = true
      toast.add({ title: 'Already an example', color: 'info' })
      return
    }
    toast.add({ title: 'Could not save example', description: getErrorMessage(err), color: 'error' })
  }
}

async function onExport(format: 'markdown' | 'json' | 'pdf') {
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

// PDF = the result as a document (for Deep Research: the report itself).
const exportItems = computed(() => [
  [
    ...(run.value?.result
      ? [{ label: run.value.mode === 'research' ? 'Report (.pdf)' : 'Result (.pdf)', icon: 'i-lucide-file-type', onSelect: () => onExport('pdf') }]
      : []),
    { label: 'Markdown (.md)', icon: 'i-lucide-file-text', onSelect: () => onExport('markdown') },
    { label: 'JSON (.json)', icon: 'i-lucide-braces', onSelect: () => onExport('json') }
  ]
])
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
        class="primary-aa max-w-3xl space-y-6"
      >
        <RunDetailHeader :run="run" />

        <UAlert
          v-if="isTheirs"
          color="neutral"
          variant="subtle"
          icon="i-lucide-user"
          :title="`${run.run_by}'s run`"
          description="You see it because you manage this agent. Rating it or running it again is theirs to do."
          data-testid="run-by-someone-else"
        />

        <div
          v-if="!isActiveRun && !isTheirs"
          class="flex items-center gap-2"
        >
          <span class="text-sm text-muted">Rate this run:</span>
          <RunRatingButton
            :run-id="runId"
            :current-rating="run.rating ?? null"
            :agent-id="run.agent_id"
          />
          <UTooltip
            v-if="run.status === 'success' && !run.pipeline_view"
            text="The agent follows this run's approach on similar tasks"
          >
            <UButton
              :icon="savedAsExample ? 'i-lucide-check' : 'i-lucide-graduation-cap'"
              size="xs"
              variant="soft"
              :color="savedAsExample ? 'success' : 'neutral'"
              class="ml-2"
              :loading="createExample.isPending.value"
              :disabled="savedAsExample"
              @click="onUseAsExample"
            >
              {{ savedAsExample ? 'Saved as example' : 'Use as example' }}
            </UButton>
          </UTooltip>
          <AgentEvalAddCaseButton
            v-if="run.status === 'success' && !run.parent_run_id && run.origin !== 'eval' && run.mode !== 'research'"
            :run-id="runId"
            :agent-id="run.agent_id"
            class="ml-2"
          />
        </div>

        <RunPendingApproval
          v-if="isWaiting"
          :run-id="runId"
          @decided="onApprovalDecided"
        />

        <RunLiveStream
          v-if="isLive"
          :run-id="runId"
          @done="onStreamDone"
          @paused="onStreamPaused"
        />

        <!-- A multi-step agent's run: its steps, live, with the runs they made -->
        <RunPipelineSteps
          v-if="run.pipeline_view"
          :steps="run.pipeline_view.steps"
          :status="run.status"
          :current-step="run.pipeline_view.current_step"
          :skipped="run.pipeline_view.skipped"
          :child-runs="(run.child_runs ?? [])"
        />

        <RunStepsCard
          v-if="!isLive && run.steps && run.steps.length > 0"
          :steps="run.steps"
        />

        <RunTraceWaterfall
          v-if="!isLive && run.steps && run.steps.length > 0"
          :run="run"
        />

        <RunGuardrailEvents
          v-if="run.guardrail_events?.length"
          :events="run.guardrail_events"
        />

        <RunMissingTools
          v-if="run.missing_tools?.length"
          :names="run.missing_tools"
          :agent-id="run.agent_id"
        />

        <RunBrowserTimeline
          v-if="!isLive && browserSteps.length"
          :run-id="runId"
          :steps="browserSteps"
        />

        <!-- (A multi-step agent's run shows its runs under its steps, above.) -->
        <RunDelegationTree
          v-if="run.is_tree_node && !run.pipeline_view"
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
          :output="run.output"
        />

        <ArtifactList
          v-if="!isLive"
          :run-id="runId"
        />

        <RunSourcesCard
          v-if="run.sources?.length"
          :sources="run.sources"
        />

        <RunErrorCard
          v-if="run.error_message"
          :error-message="run.error_message"
        />
      </div>
    </template>
  </UDashboardPanel>
</template>
