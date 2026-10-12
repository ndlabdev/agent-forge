<script setup lang="ts">
import { useWorkflowRunQuery } from '~/queries/useWorkflows'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const runId = route.params.id as string
const isLive = ref(false)

const { data: runData, isLoading, refetch } = useWorkflowRunQuery(runId)
const run = computed(() => runData.value?.data)
const isActiveRun = computed(() => run.value?.status === 'pending' || run.value?.status === 'running')
const isWaitingApproval = computed(() => run.value?.status === 'waiting_approval')
// Runs made before steps were recorded on a run can't be grouped by step.
const hasStepView = computed(() => !!run.value?.step_defs?.length
  && (run.value.child_runs ?? []).every(r => r.workflow_step != null))
// Steps before the current one are done; the current one counts once the run ends.
const progress = computed(() => {
  if (!run.value || !run.value.total_steps) return 0
  if (run.value.status === 'success') return 100
  const done = Math.max(0, run.value.current_step - 1)
  return Math.round((Math.min(done, run.value.total_steps) / run.value.total_steps) * 100)
})
const showLog = ref(false)

watchEffect(() => {
  isLive.value = !!isActiveRun.value
})

async function onStreamDone() {
  await refetch()
  isLive.value = false
}

const metaItems = computed(() => {
  if (!run.value) return []
  const items = []
  if (run.value.total_steps) {
    items.push({ icon: 'i-lucide-layers', label: `${run.value.total_steps} steps` })
  }
  if (run.value.duration_ms) {
    items.push({ icon: 'i-lucide-timer', label: formatDuration(run.value.duration_ms) })
  }
  if (run.value.total_cost) {
    items.push({ icon: 'i-lucide-dollar-sign', label: formatCost(run.value.total_cost) })
  }
  if (run.value.total_credits_used) {
    items.push({ icon: 'i-lucide-coins', label: formatCredits(run.value.total_credits_used) })
  }
  return items
})
</script>

<template>
  <UDashboardPanel id="workflow-run-detail">
    <template #header>
      <UDashboardNavbar title="Workflow Run">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            v-if="run?.workflow_id"
            :to="`/workflows/${run.workflow_id}`"
            color="neutral"
            variant="ghost"
            icon="i-lucide-arrow-left"
          >
            Back to Workflow
          </UButton>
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
        <!-- Header card -->
        <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-6">
          <div class="flex items-start justify-between gap-4">
            <div class="flex-1 min-w-0">
              <div class="flex items-center gap-3 mb-2">
                <NuxtLink
                  v-if="run.workflow_name"
                  :to="`/workflows/${run.workflow_id}`"
                  class="inline-flex items-center gap-1.5 px-2 py-1 rounded-lg bg-violet-50 dark:bg-violet-950 text-violet-600 dark:text-violet-400 text-xs font-medium hover:bg-violet-100 dark:hover:bg-violet-900 transition-colors"
                >
                  <UIcon
                    name="i-lucide-git-branch"
                    class="w-3 h-3"
                  />
                  {{ run.workflow_name }}
                </NuxtLink>
              </div>

              <h1 class="text-lg font-semibold leading-snug">
                {{ run.input }}
              </h1>

              <p class="text-xs text-muted mt-2">
                {{ formatDateTime(run.created_at) }}
              </p>
            </div>

            <RunStatusBadge
              :status="run.status"
              class="shrink-0"
            />
          </div>

          <!-- Progress -->
          <div class="mt-4 pt-4 border-t border-gray-100 dark:border-gray-800">
            <div class="flex items-center justify-between mb-1.5">
              <span class="text-xs text-muted">
                Step {{ run.current_step }} of {{ run.total_steps }}
              </span>
              <span class="text-xs font-medium">
                {{ progress }}%
              </span>
            </div>
            <div class="h-1.5 rounded-full bg-gray-100 dark:bg-gray-800 overflow-hidden">
              <div
                class="h-full rounded-full transition-all duration-500"
                :class="run.status === 'error' || run.status === 'timeout' ? 'bg-red-500' : run.status === 'waiting_approval' ? 'bg-orange-500' : 'bg-violet-500'"
                :style="{ width: `${progress}%` }"
              />
            </div>
          </div>

          <!-- Meta pills -->
          <div
            v-if="metaItems.length"
            class="flex items-center gap-3 flex-wrap mt-4 pt-4 border-t border-gray-100 dark:border-gray-800"
          >
            <div
              v-for="(item, idx) in metaItems"
              :key="idx"
              class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-gray-50 dark:bg-gray-800 text-xs text-muted"
            >
              <UIcon
                :name="item.icon"
                class="w-3.5 h-3.5"
              />
              {{ item.label }}
            </div>
          </div>
        </div>

        <!-- Paused at an approval step -->
        <WorkflowPendingApproval
          v-if="isWaitingApproval"
          :workflow-run-id="runId"
          @decided="refetch()"
        />

        <!-- Step by step, live -->
        <WorkflowRunSteps
          v-if="hasStepView"
          :steps="run.step_defs ?? []"
          :status="run.status"
          :current-step="run.current_step"
          :child-runs="(run.child_runs ?? []).map(r => ({ ...r, step: r.workflow_step ?? null }))"
        />

        <!-- Live activity (also tells the page when the run ends) -->
        <div v-if="isLive">
          <button
            v-if="hasStepView"
            type="button"
            class="flex items-center gap-1.5 text-xs text-muted hover:text-default mb-2"
            @click="showLog = !showLog"
          >
            <UIcon
              :name="showLog ? 'i-lucide-chevron-down' : 'i-lucide-chevron-right'"
              class="size-3.5"
            />
            Activity log
          </button>
          <WorkflowLiveStream
            v-show="showLog || !hasStepView"
            :workflow-run-id="runId"
            @done="onStreamDone"
          />
        </div>

        <!-- Step runs as a plain list (runs from before steps were recorded) -->
        <div
          v-if="!hasStepView && !isLive && run.child_runs && run.child_runs.length > 0"
          class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 overflow-hidden"
        >
          <div class="flex items-center gap-2 px-5 py-3 border-b border-gray-100 dark:border-gray-800 bg-gray-50 dark:bg-gray-800/50">
            <UIcon
              name="i-lucide-list"
              class="w-4 h-4 text-violet-600 dark:text-violet-400"
            />
            <h3 class="text-sm font-semibold">
              Step Runs
            </h3>
            <span class="text-xs text-muted ml-auto">
              {{ run.child_runs.length }} {{ run.child_runs.length === 1 ? 'run' : 'runs' }}
            </span>
          </div>
          <div class="divide-y divide-gray-100 dark:divide-gray-800">
            <NuxtLink
              v-for="(childRun, idx) in run.child_runs"
              :key="childRun.id"
              :to="`/runs/${childRun.id}`"
              class="flex items-center gap-3 px-5 py-3 hover:bg-gray-50 dark:hover:bg-gray-800/50 transition-colors"
            >
              <span class="text-xs font-semibold text-muted w-8">
                #{{ idx + 1 }}
              </span>
              <RunStatusBadge :status="childRun.status" />
              <div class="flex-1 min-w-0">
                <p class="text-sm truncate">
                  {{ childRun.task }}
                </p>
                <p class="text-xs text-muted mt-0.5">
                  <span v-if="childRun.agent_name">{{ childRun.agent_name }}</span>
                  <span v-if="childRun.duration_ms"> · {{ formatDuration(childRun.duration_ms) }}</span>
                  <span v-if="childRun.total_cost"> · {{ formatCost(childRun.total_cost) }}</span>
                </p>
              </div>
            </NuxtLink>
          </div>
        </div>

        <!-- Result -->
        <div
          v-if="run.result"
          class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 overflow-hidden"
        >
          <div class="flex items-center gap-2 px-5 py-3 border-b border-gray-100 dark:border-gray-800 bg-gray-50 dark:bg-gray-800/50">
            <UIcon
              name="i-lucide-file-text"
              class="w-4 h-4 text-green-600 dark:text-green-400"
            />
            <h3 class="text-sm font-semibold">
              Result
            </h3>
          </div>
          <div class="p-5">
            <p class="text-sm leading-relaxed whitespace-pre-wrap">
              {{ run.result }}
            </p>
          </div>
        </div>

        <!-- Error -->
        <div
          v-if="run.error_message"
          class="rounded-xl border border-red-200 dark:border-red-900/50 bg-red-50 dark:bg-red-950/30 overflow-hidden"
        >
          <div class="flex items-center gap-2 px-5 py-3 border-b border-red-100 dark:border-red-900/50">
            <UIcon
              name="i-lucide-x-circle"
              class="w-4 h-4 text-red-600 dark:text-red-400"
            />
            <h3 class="text-sm font-semibold text-red-700 dark:text-red-400">
              Error
            </h3>
          </div>
          <div class="p-5">
            <p class="text-sm text-red-700 dark:text-red-300">
              {{ run.error_message }}
            </p>
          </div>
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
