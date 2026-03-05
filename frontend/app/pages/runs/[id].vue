<script setup lang="ts">
import { useRunQuery, useExportRun } from '~/queries/useRuns'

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

const { exportRun } = useExportRun()
const toast = useToast()
const exporting = ref(false)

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

const modelLabel = computed(() => {
  if (!run.value?.model_used) return null
  return MODEL_LABELS[run.value.model_used] ?? run.value.model_used
})

const metaItems = computed(() => {
  if (!run.value) return []
  const items = []
  if (run.value.model_used) {
    items.push({ icon: 'i-lucide-cpu', label: modelLabel.value })
  }
  if (run.value.duration_ms) {
    items.push({ icon: 'i-lucide-timer', label: formatDuration(run.value.duration_ms) })
  }
  if (run.value.total_tokens) {
    items.push({ icon: 'i-lucide-hash', label: `${run.value.total_tokens.toLocaleString()} tokens` })
  }
  if (run.value.total_cost) {
    items.push({ icon: 'i-lucide-dollar-sign', label: formatCost(run.value.total_cost) })
  }
  if (run.value.credits_used != null) {
    items.push({ icon: 'i-lucide-coins', label: formatCredits(run.value.credits_used) })
  }
  return items
})

const ERROR_CATEGORIES: Record<string, { label: string, icon: string }> = {
  timeout: { label: 'Timeout', icon: 'i-lucide-clock' },
  budget_exceeded: { label: 'Budget Exceeded', icon: 'i-lucide-wallet' },
  step_limit: { label: 'Step Limit', icon: 'i-lucide-list-ordered' },
  rate_limit: { label: 'Rate Limited', icon: 'i-lucide-gauge' },
  tool_error: { label: 'Tool Error', icon: 'i-lucide-wrench' },
  other: { label: 'Error', icon: 'i-lucide-x-circle' }
}

function classifyError(msg: string): string {
  const lower = msg.toLowerCase()
  if (lower.includes('timeout') || lower.includes('timed out')) return 'timeout'
  if (lower.includes('budget limit') || lower.includes('insufficient credits')) return 'budget_exceeded'
  if (lower.includes('max steps') || lower.includes('max_tool_calls')) return 'step_limit'
  if (lower.includes('rate limit') || lower.includes('429')) return 'rate_limit'
  if (lower.includes('unknown tool') || lower.includes('tool execution')) return 'tool_error'
  return 'other'
}

const errorCategory = computed(() => {
  if (!run.value?.error_message) return null
  return classifyError(run.value.error_message)
})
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
        <!-- Header card -->
        <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-6">
          <div class="flex items-start justify-between gap-4">
            <div class="flex-1 min-w-0">
              <div class="flex items-center gap-3 mb-2">
                <NuxtLink
                  v-if="run.agent_name"
                  :to="`/agents/${run.agent_id}`"
                  class="inline-flex items-center gap-1.5 px-2 py-1 rounded-lg bg-primary-50 dark:bg-primary-950 text-primary-600 dark:text-primary-400 text-xs font-medium hover:bg-primary-100 dark:hover:bg-primary-900 transition-colors"
                >
                  <UIcon
                    name="i-lucide-bot"
                    class="w-3 h-3"
                  />
                  {{ run.agent_name }}
                </NuxtLink>
                <span
                  v-else
                  class="inline-flex items-center gap-1.5 px-2 py-1 rounded-lg bg-gray-100 dark:bg-gray-800 text-xs text-muted"
                >
                  <UIcon
                    name="i-lucide-bot-off"
                    class="w-3 h-3"
                  />
                  Deleted agent
                </span>
                <NuxtLink
                  v-if="run.workflow_run_id"
                  :to="`/workflows/runs/${run.workflow_run_id}`"
                  class="inline-flex items-center gap-1.5 px-2 py-1 rounded-lg bg-violet-50 dark:bg-violet-950 text-violet-600 dark:text-violet-400 text-xs font-medium hover:bg-violet-100 dark:hover:bg-violet-900 transition-colors"
                >
                  <UIcon
                    name="i-lucide-git-branch"
                    class="w-3 h-3"
                  />
                  Workflow Run
                </NuxtLink>
              </div>

              <h1 class="text-lg font-semibold leading-snug">
                {{ run.task }}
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

        <!-- Live stream -->
        <div v-if="isLive">
          <RunLiveStream
            :run-id="runId"
            @done="onStreamDone"
          />
        </div>

        <!-- Steps timeline (completed runs) -->
        <div
          v-if="!isLive && run.steps && run.steps.length > 0"
          class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 overflow-hidden"
        >
          <div class="flex items-center gap-2 px-5 py-3 border-b border-gray-100 dark:border-gray-800 bg-gray-50 dark:bg-gray-800/50">
            <UIcon
              name="i-lucide-list"
              class="w-4 h-4 text-indigo-600 dark:text-indigo-400"
            />
            <h3 class="text-sm font-semibold">
              Execution Steps
            </h3>
            <span class="text-xs text-muted ml-auto">
              {{ run.steps.length }} {{ run.steps.length === 1 ? 'step' : 'steps' }}
            </span>
          </div>
          <div class="p-5">
            <RunStepsTimeline :steps="run.steps" />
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
              :name="ERROR_CATEGORIES[errorCategory ?? 'other']?.icon ?? 'i-lucide-x-circle'"
              class="w-4 h-4 text-red-600 dark:text-red-400"
            />
            <h3 class="text-sm font-semibold text-red-700 dark:text-red-400">
              Error
            </h3>
            <UBadge v-if="errorCategory" size="xs" color="error" variant="subtle">
              {{ ERROR_CATEGORIES[errorCategory]?.label ?? errorCategory }}
            </UBadge>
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
