<script setup lang="ts">
import type { ABTestRunOut } from '~/types/ab-test'
import { useABTestDetailQuery, useABTestRunsQuery } from '~/queries/useABTests'

interface Props {
  agentId: string
  testId: string
}

const props = defineProps<Props>()

const emit = defineEmits<{
  close: []
}>()

const agentId = toRef(props, 'agentId')
const testId = toRef(props, 'testId')

const { data: detailData, isLoading: detailLoading } = useABTestDetailQuery(agentId, testId)
const { data: runsData, isLoading: runsLoading } = useABTestRunsQuery(agentId, testId)

const test = computed(() => detailData.value?.data)
const variants = computed(() => test.value?.variants ?? [])
const tasks = computed(() => test.value?.tasks ?? [])
const runs = computed(() => runsData.value?.data ?? [])

const isRunning = computed(() => test.value?.status === 'running')

const progress = computed(() => {
  if (!test.value || test.value.total_runs === 0) return 0
  return Math.round((test.value.completed_runs / test.value.total_runs) * 100)
})

// Best variant by different metrics
const bestByMetric = computed(() => {
  const completed = variants.value.filter(v => v.total_runs > 0)
  if (completed.length === 0) return {}

  const best: Record<string, string> = {}

  const withCost = completed.filter(v => v.avg_cost != null)
  if (withCost.length > 0) {
    best.cost = withCost.reduce((a, b) => (a.avg_cost! < b.avg_cost! ? a : b)).id
  }

  const withDuration = completed.filter(v => v.avg_duration_ms != null)
  if (withDuration.length > 0) {
    best.speed = withDuration.reduce((a, b) => (a.avg_duration_ms! < b.avg_duration_ms! ? a : b)).id
  }

  const withSuccess = completed.filter(v => v.success_rate != null)
  if (withSuccess.length > 0) {
    best.success = withSuccess.reduce((a, b) => (a.success_rate! > b.success_rate! ? a : b)).id
  }

  return best
})

const GRID_COLS_MAP: Record<number, string> = {
  1: 'grid-cols-1',
  2: 'grid-cols-1 sm:grid-cols-2',
  3: 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-3'
}

const variantGridClass = computed(() =>
  GRID_COLS_MAP[variants.value.length] ?? 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-3'
)

// Build O(1) lookup map for variant+task → run
const runLookup = computed(() => {
  const map = new Map<string, ABTestRunOut>()
  for (const r of runs.value) {
    map.set(`${r.variant_id}:${r.task_index}`, r)
  }
  return map
})

function getRunForCell(variantId: string, taskIndex: number) {
  return runLookup.value.get(`${variantId}:${taskIndex}`)
}

const statusColorMap: Record<string, string> = {
  success: 'text-green-600 dark:text-green-400',
  error: 'text-red-500 dark:text-red-400',
  timeout: 'text-amber-600 dark:text-amber-400'
}
</script>

<template>
  <div class="rounded-xl border border-default bg-default overflow-hidden">
    <!-- Header -->
    <div class="flex items-center justify-between px-5 py-4 border-b border-default bg-elevated/30">
      <div class="flex items-center gap-3 min-w-0">
        <div class="flex items-center justify-center size-9 rounded-lg bg-primary/10 shrink-0">
          <UIcon
            name="i-lucide-bar-chart-3"
            class="size-4.5 text-primary"
          />
        </div>
        <div class="min-w-0">
          <h3 class="text-sm font-semibold truncate">
            {{ test?.name ?? 'Test Results' }}
          </h3>
          <div
            v-if="test"
            class="flex items-center gap-2 mt-0.5"
          >
            <UBadge
              :color="AB_TEST_STATUS_COLORS[test.status] ?? 'neutral'"
              variant="subtle"
              size="xs"
            >
              {{ AB_TEST_STATUS_LABELS[test.status] ?? test.status }}
            </UBadge>
            <span class="text-xs text-muted tabular-nums">{{ test.completed_runs }}/{{ test.total_runs }} runs</span>
          </div>
        </div>
      </div>
      <UButton
        icon="i-lucide-x"
        size="sm"
        color="neutral"
        variant="ghost"
        @click="emit('close')"
      />
    </div>

    <!-- Loading -->
    <div
      v-if="detailLoading || runsLoading"
      class="p-5 space-y-4"
    >
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <USkeleton class="h-36 rounded-xl" />
        <USkeleton class="h-36 rounded-xl" />
      </div>
      <USkeleton class="h-48 rounded-xl" />
    </div>

    <!-- Content -->
    <div
      v-else-if="test"
      class="p-5 space-y-6"
    >
      <!-- Progress for running tests -->
      <div
        v-if="isRunning"
        class="rounded-xl border border-blue-200 dark:border-blue-800 bg-blue-50/50 dark:bg-blue-950/20 p-4"
      >
        <div class="flex items-center gap-2 mb-2.5">
          <div class="size-2 rounded-full bg-blue-500 animate-pulse" />
          <span class="text-xs font-medium text-blue-700 dark:text-blue-300">Test in progress</span>
          <span class="text-xs text-blue-600/70 dark:text-blue-400/70 tabular-nums ml-auto">{{ progress }}%</span>
        </div>
        <UProgress
          :value="progress"
          size="sm"
          color="info"
        />
        <p class="text-xs text-blue-600/70 dark:text-blue-400/70 mt-2 tabular-nums">
          {{ test.completed_runs }} of {{ test.total_runs }} runs completed
        </p>
      </div>

      <!-- Error message -->
      <div
        v-if="test.error_message"
        class="flex items-start gap-3 rounded-xl border border-red-200 dark:border-red-800 bg-red-50/50 dark:bg-red-950/20 p-4"
      >
        <div class="flex items-center justify-center size-8 rounded-lg bg-red-100 dark:bg-red-900/50 shrink-0">
          <UIcon
            name="i-lucide-alert-triangle"
            class="size-4 text-red-600 dark:text-red-400"
          />
        </div>
        <div>
          <p class="text-sm font-medium text-red-700 dark:text-red-300">
            {{ test.status === 'failed' ? 'Test Failed' : 'Completed with Errors' }}
          </p>
          <p class="text-xs text-red-600/80 dark:text-red-400/80 mt-0.5">
            {{ test.error_message }}
          </p>
        </div>
      </div>

      <!-- Variant comparison cards -->
      <div v-if="variants.length > 0">
        <div class="flex items-center gap-2 mb-3">
          <UIcon
            name="i-lucide-git-branch"
            class="size-4 text-muted"
          />
          <h4 class="text-sm font-semibold">
            Variant Comparison
          </h4>
        </div>
        <div
          class="grid gap-3"
          :class="variantGridClass"
        >
          <AgentAbTestVariantCard
            v-for="variant in variants"
            :key="variant.id"
            :variant="variant"
            :is-best-cost="bestByMetric.cost === variant.id"
            :is-best-speed="bestByMetric.speed === variant.id"
            :is-best-success="bestByMetric.success === variant.id"
          />
        </div>
      </div>

      <!-- Task × Variant matrix -->
      <div v-if="tasks.length > 0 && runs.length > 0">
        <div class="flex items-center gap-2 mb-3">
          <UIcon
            name="i-lucide-table-2"
            class="size-4 text-muted"
          />
          <h4 class="text-sm font-semibold">
            Results by Task
          </h4>
        </div>
        <div class="rounded-xl border border-default overflow-hidden">
          <div class="overflow-x-auto">
            <table class="w-full text-xs">
              <thead>
                <tr class="bg-elevated/50">
                  <th class="text-left py-2.5 px-4 font-medium text-muted w-1/4">
                    Task
                  </th>
                  <th
                    v-for="variant in variants"
                    :key="variant.id"
                    class="text-left py-2.5 px-4 font-medium text-muted"
                  >
                    <span class="inline-flex items-center gap-1.5">
                      <UIcon
                        name="i-lucide-git-branch"
                        class="size-3"
                      />
                      {{ variant.name }}
                    </span>
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="(task, taskIdx) in tasks"
                  :key="taskIdx"
                  class="border-t border-default hover:bg-elevated/30 transition-colors"
                >
                  <td class="py-3 px-4 align-top">
                    <div class="flex items-start gap-2">
                      <span class="text-[10px] font-medium text-muted bg-elevated rounded px-1.5 py-0.5 shrink-0 tabular-nums">{{ taskIdx + 1 }}</span>
                      <span class="line-clamp-2 text-muted">{{ task }}</span>
                    </div>
                  </td>
                  <td
                    v-for="variant in variants"
                    :key="variant.id"
                    class="py-3 px-4 align-top"
                  >
                    <template
                      v-for="(cellRun, cellKey) in [getRunForCell(variant.id, taskIdx)]"
                      :key="cellKey"
                    >
                      <template v-if="cellRun && cellRun.status">
                        <div class="space-y-1">
                          <span
                            class="inline-flex items-center gap-1 text-[11px] font-medium"
                            :class="statusColorMap[cellRun.status] ?? 'text-muted'"
                          >
                            <UIcon
                              :name="cellRun.status === 'success' ? 'i-lucide-check-circle' : cellRun.status === 'timeout' ? 'i-lucide-clock' : 'i-lucide-x-circle'"
                              class="size-3"
                            />
                            {{ cellRun.status }}
                          </span>
                          <div
                            v-if="cellRun.status === 'success'"
                            class="flex items-center gap-2 text-[11px] text-muted tabular-nums"
                          >
                            <span>{{ formatDuration(cellRun.duration_ms) }}</span>
                            <span class="text-default/30">&middot;</span>
                            <span>${{ (cellRun.total_cost ?? 0).toFixed(4) }}</span>
                          </div>
                        </div>
                      </template>
                      <span
                        v-else
                        class="text-muted/50"
                      >&mdash;</span>
                    </template>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
