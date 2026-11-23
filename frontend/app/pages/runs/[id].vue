<script setup lang="ts">
import { useCancelRunMutation, useRunQuery, useExportRun, useRerunMutation } from '~/queries/useRuns'
import { useCreateExampleMutation } from '~/queries/useExamples'
import { canRunAgain, errorNext, runOrigin } from '~/utils/runs'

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
// A multi-step agent's run costs what its steps' runs cost.
const credits = computed(() => run.value?.pipeline_view?.credits ?? run.value?.credits_used ?? 0)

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
// Only a run that stands on its own: a step's run, a chat turn, an eval's case
// or a widget visitor's question can't (docs/RUNS_UI_PLAN.md Q2).
const canRerun = computed(() => !!run.value && canRunAgain(run.value))
const origin = computed(() => run.value ? runOrigin(run.value) : null)
const errorHelp = computed(() => run.value ? errorNext(run.value) : null)

// Tabs (docs/RUNS_UI_PLAN.md Q3): the answer first; the rest a click away.
const stepCount = computed(() => run.value?.pipeline_view?.total_steps ?? run.value?.steps?.length ?? 0)
// (A run's team — its sub-agents — is shown above the tabs: RunTeamView.)
const hasSteps = computed(() => !!run.value && (stepCount.value > 0
  || !!run.value.guardrail_events?.length || !!run.value.missing_tools?.length))
const hasTrace = computed(() => !isLive.value && !!run.value?.steps?.length)
const sourceCount = computed(() => run.value?.sources?.length ?? 0)
const activeTab = useTabHash(new Set(['result', 'steps', 'trace', 'sources', 'details']), 'result')
const tabs = computed(() => [
  { label: 'Result', value: 'result' },
  ...(hasSteps.value ? [{ label: stepCount.value ? `Steps (${stepCount.value})` : 'Steps', value: 'steps' }] : []),
  ...(hasTrace.value ? [{ label: 'Trace', value: 'trace' }] : []),
  ...(sourceCount.value ? [{ label: `Sources (${sourceCount.value})`, value: 'sources' }] : []),
  { label: 'Details', value: 'details' }
])
// A tab this run doesn't have (an old link): the result.
watch(tabs, (t) => {
  if (run.value && !t.some(x => x.value === activeTab.value)) activeTab.value = 'result'
})
const rerunMutation = useRerunMutation()

// Stop: your own run that is still going and isn't a step of another (that
// one stops with the run it belongs to).
const cancelMutation = useCancelRunMutation()
const stopping = ref(false)
const canStop = computed(() => !!run.value && isActiveRun.value && !isTheirs.value
  && run.value.source !== 'step' && !run.value.parent_run_id)

async function onStop() {
  try {
    const res = await cancelMutation.mutateAsync(runId)
    if (res.data.status === 'cancelled') {
      toast.add({ title: 'Run stopped', description: 'Nothing was charged.', color: 'success' })
      forceLive.value = false
      await refetch()
    } else {
      stopping.value = true
      toast.add({ title: 'Stopping', description: 'It ends after the step it is on, charged as a finished run.', color: 'info' })
    }
  } catch (err: unknown) {
    if (getErrorCode(err) === 'RUN_FINISHED') {
      await refetch()
      return
    }
    toast.add({ title: 'Couldn\'t stop the run', description: getErrorMessage(err), color: 'error' })
  }
}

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
      <AppNavbar title="Run">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <div class="flex items-center gap-2">
            <UButton
              v-if="run?.source === 'chat' && origin"
              :to="origin.to"
              icon="i-lucide-message-square"
              color="neutral"
              variant="outline"
              size="sm"
              label="Open conversation"
            />
            <UButton
              v-if="run?.source === 'step' && origin"
              :to="origin.to"
              icon="i-lucide-corner-left-up"
              color="neutral"
              variant="outline"
              size="sm"
              label="The run it belongs to"
            />
            <UButton
              v-if="canStop"
              icon="i-lucide-circle-stop"
              color="error"
              variant="outline"
              size="sm"
              :loading="cancelMutation.isPending.value || stopping"
              :label="stopping ? 'Stopping…' : 'Stop'"
              data-testid="run-stop"
              @click="onStop"
            />
            <UButton
              v-if="canRerun"
              icon="i-lucide-refresh-cw"
              size="sm"
              class="primary-aa"
              :loading="rerunMutation.isPending.value"
              label="Run again"
              @click="onRerun"
            />
            <UDropdownMenu
              v-if="canExport"
              :items="exportItems"
            >
              <UButton
                icon="i-lucide-download"
                color="neutral"
                variant="ghost"
                size="sm"
                :loading="exporting"
                label="Export"
              />
            </UDropdownMenu>
          </div>
        </template>
      </AppNavbar>
    </template>

    <template #body>
      <div class="primary-aa max-w-4xl space-y-5">
        <UButton
          to="/runs"
          icon="i-lucide-arrow-left"
          color="neutral"
          variant="ghost"
          size="sm"
          label="Runs"
          class="-ml-2"
        />

        <div
          v-if="isLoading"
          class="space-y-4"
          aria-busy="true"
        >
          <USkeleton class="h-10 w-3/4 rounded-lg" />
          <USkeleton class="h-6 w-1/2 rounded-lg" />
          <USkeleton class="h-40 w-full rounded-xl" />
        </div>

        <UEmpty
          v-else-if="!run"
          icon="i-lucide-play-circle"
          title="Run not found"
          description="It may have been deleted, or you can't see it."
          :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }, { label: 'Runs', to: '/runs' }]"
        />

        <template v-else>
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

          <!-- A run with sub-agents: its team first (docs/features/multi-agent.md §5). -->
          <RunTeamView
            v-if="run.is_tree_node && !run.pipeline_view"
            :run-id="runId"
            :live="isActiveRun"
          />

          <UTabs
            v-model="activeTab"
            :items="tabs"
            :content="false"
            variant="link"
            class="w-full min-w-0"
            :ui="{ list: 'overflow-x-auto overflow-y-hidden', trigger: 'shrink-0' }"
          />

          <!-- Result -->
          <div
            v-if="activeTab === 'result'"
            class="space-y-5"
          >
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

            <!-- A multi-step agent's run, live: where it is -->
            <RunPipelineSteps
              v-if="run.pipeline_view && isActiveRun"
              :steps="run.pipeline_view.steps"
              :status="run.status"
              :current-step="run.pipeline_view.current_step"
              :skipped="run.pipeline_view.skipped"
              :child-runs="(run.child_runs ?? [])"
            />

            <!-- Stopped by a person: not a failure. -->
            <UAlert
              v-if="run.status === 'cancelled'"
              color="neutral"
              variant="subtle"
              icon="i-lucide-circle-stop"
              title="This run was stopped before it finished"
              :description="credits ? 'It was charged for the work it had done.' : 'Nothing was charged.'"
              data-testid="run-stopped"
            />
            <RunErrorCard
              v-else-if="run.error_message"
              :error-message="run.error_message"
              :next="errorHelp"
            />

            <RunResultCard
              v-if="run.result"
              :result="run.result"
              :output="run.output"
            />

            <RunGeneratedFiles
              v-if="generatedFiles.length"
              :run-id="runId"
              :files="generatedFiles"
            />

            <ArtifactList
              v-if="!isLive"
              :run-id="runId"
            />

            <p
              v-if="!isActiveRun && !run.result && !run.error_message"
              class="text-sm text-toned"
            >
              It finished without an answer.
            </p>

            <div
              v-if="!isActiveRun && !isTheirs && run.status !== 'cancelled'"
              class="flex flex-wrap items-center gap-2"
            >
              <span class="text-sm text-toned">Rate this run:</span>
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
                  variant="outline"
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
          </div>

          <!-- Steps -->
          <div
            v-else-if="activeTab === 'steps'"
            class="space-y-5"
          >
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
            <p
              v-else-if="isLive && !run.pipeline_view"
              class="text-sm text-toned"
            >
              Its steps show here when it has finished — follow it live on Result.
            </p>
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
          </div>

          <!-- Trace -->
          <RunTraceWaterfall
            v-else-if="activeTab === 'trace' && hasTrace"
            :run="run"
          />

          <!-- Sources -->
          <RunSourcesCard
            v-else-if="activeTab === 'sources' && run.sources?.length"
            :sources="run.sources"
          />

          <!-- Details -->
          <RunDetailsPanel
            v-else
            :run="run"
          />
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
