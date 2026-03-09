<script setup lang="ts">
import type { StatusCounts } from '~/types/analytics'

const props = defineProps<{
  statusCounts: StatusCounts | undefined
  totalRuns: number
  loading: boolean
  error: boolean
}>()

const STATUS_CONFIG: Record<string, { label: string, icon: string, color: string }> = {
  success: { label: 'Success', icon: 'i-lucide-check-circle', color: 'text-green-500' },
  error: { label: 'Error', icon: 'i-lucide-x-circle', color: 'text-red-500' },
  timeout: { label: 'Timeout', icon: 'i-lucide-clock', color: 'text-amber-500' },
  running: { label: 'Running', icon: 'i-lucide-loader', color: 'text-blue-500' },
  pending: { label: 'Pending', icon: 'i-lucide-circle-dashed', color: 'text-gray-400' }
}

const successRate = computed(() => {
  if (!props.statusCounts || !props.totalRuns) return 0
  return Math.round((props.statusCounts.success / props.totalRuns) * 100)
})

const entries = computed(() => {
  if (!props.statusCounts) return []
  const counts = props.statusCounts
  return (['success', 'error', 'timeout', 'running', 'pending'] as const)
    .filter(key => counts[key] > 0)
    .map(key => ({
      key,
      count: counts[key],
      ...STATUS_CONFIG[key]
    }))
})
</script>

<template>
  <div class="h-full flex flex-col rounded-xl border border-default bg-default">
    <div class="px-5 py-4 border-b border-default">
      <h2 class="text-sm font-semibold">
        Run Status
      </h2>
    </div>

    <div class="flex-1 px-5 py-4">
      <div
        v-if="loading"
        class="space-y-3"
      >
        <USkeleton
          v-for="i in 3"
          :key="i"
          class="h-8 rounded-lg"
        />
      </div>

      <div
        v-else-if="error"
        class="py-6 text-center"
      >
        <UIcon
          name="i-lucide-alert-triangle"
          class="size-8 text-red-400 mx-auto mb-3"
        />
        <p class="text-sm text-muted">
          Failed to load status data
        </p>
      </div>

      <div
        v-else-if="totalRuns === 0"
        class="py-6 text-center"
      >
        <UIcon
          name="i-lucide-pie-chart"
          class="size-8 text-muted mx-auto mb-3"
        />
        <p class="text-sm text-muted">
          No data yet
        </p>
      </div>

      <div v-else>
        <!-- Success rate highlight -->
        <div class="flex items-center gap-3 mb-4">
          <div class="relative size-14 shrink-0">
            <svg
              viewBox="0 0 36 36"
              class="size-14 -rotate-90"
            >
              <circle
                cx="18"
                cy="18"
                r="15.5"
                fill="none"
                stroke="currentColor"
                stroke-width="3"
                class="text-gray-100 dark:text-gray-800"
              />
              <circle
                cx="18"
                cy="18"
                r="15.5"
                fill="none"
                stroke="currentColor"
                stroke-width="3"
                stroke-linecap="round"
                class="text-green-500"
                :stroke-dasharray="`${successRate * 0.974} 100`"
              />
            </svg>
            <span class="absolute inset-0 flex items-center justify-center text-xs font-bold tabular-nums">
              {{ successRate }}%
            </span>
          </div>
          <div>
            <p class="text-sm font-semibold">
              Success Rate
            </p>
            <p class="text-xs text-muted">
              {{ statusCounts?.success ?? 0 }} of {{ totalRuns }} runs
            </p>
          </div>
        </div>

        <!-- Status breakdown -->
        <div class="space-y-1.5">
          <div
            v-for="entry in entries"
            :key="entry.key"
            class="flex items-center gap-2.5 rounded-lg px-3 py-2 hover:bg-elevated/50 transition-colors"
          >
            <UIcon
              :name="entry.icon"
              class="size-4 shrink-0"
              :class="entry.color"
            />
            <span class="text-sm flex-1">{{ entry.label }}</span>
            <span class="text-sm font-semibold tabular-nums">{{ entry.count }}</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
