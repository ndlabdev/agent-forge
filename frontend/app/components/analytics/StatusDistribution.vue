<script setup lang="ts">
import type { StatusCounts } from '~/types/analytics'

const props = defineProps<{
  statusCounts: StatusCounts | undefined
  totalRuns: number
  loading: boolean
}>()

const STATUS_COLORS: Record<string, string> = {
  success: '#34d399',
  error: '#f87171',
  timeout: '#fbbf24',
  running: '#60a5fa',
  pending: '#9ca3af'
}

const STATUS_LABELS: Record<string, string> = {
  success: 'Success',
  error: 'Error',
  timeout: 'Timeout',
  running: 'Running',
  pending: 'Pending'
}

const STATUS_ICONS: Record<string, string> = {
  success: 'i-lucide-check-circle',
  error: 'i-lucide-x-circle',
  timeout: 'i-lucide-clock',
  running: 'i-lucide-loader',
  pending: 'i-lucide-circle-dashed'
}

const statusEntries = computed(() => {
  if (!props.statusCounts) return []
  const counts = props.statusCounts
  const total = props.totalRuns || 1
  return (['success', 'error', 'timeout', 'pending', 'running'] as const)
    .filter(key => counts[key] > 0)
    .map(key => ({ key, count: counts[key], pct: Math.round((counts[key] / total) * 100) }))
})

const chartData = computed(() => statusEntries.value.map(e => e.count))
const chartCategories = computed(() =>
  Object.fromEntries(statusEntries.value.map(e => [
    STATUS_LABELS[e.key] ?? e.key,
    { name: STATUS_LABELS[e.key] ?? e.key, color: STATUS_COLORS[e.key] ?? '#94a3b8' }
  ]))
)
</script>

<template>
  <div class="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900">
    <div class="px-5 pt-5">
      <h3 class="text-sm font-semibold">
        Status Distribution
      </h3>
      <p class="text-xs text-muted mt-0.5">
        Outcomes of your agent runs
      </p>
    </div>

    <div class="px-5 pb-5 pt-4">
      <div
        v-if="loading"
        class="h-[300px]"
      >
        <USkeleton class="h-full rounded-lg" />
      </div>

      <div
        v-else-if="statusEntries.length === 0"
        class="h-[300px] flex flex-col items-center justify-center gap-3"
      >
        <div class="flex items-center justify-center w-12 h-12 rounded-xl bg-gray-100 dark:bg-gray-800">
          <UIcon
            name="i-lucide-pie-chart"
            class="w-6 h-6 text-muted"
          />
        </div>
        <p class="text-sm text-muted">
          No data available
        </p>
      </div>

      <div v-else>
        <div class="flex justify-center">
          <DonutChart
            :data="chartData"
            :categories="chartCategories"
            :height="180"
            :radius="2"
            :arc-width="24"
            :pad-angle="0.04"
            hide-legend
            :duration="600"
          />
        </div>

        <div class="mt-5 space-y-2">
          <div
            v-for="entry in statusEntries"
            :key="entry.key"
            class="flex items-center gap-3 rounded-lg px-3 py-2.5 bg-gray-50 dark:bg-gray-800/50"
          >
            <div
              class="flex items-center justify-center w-8 h-8 rounded-lg shrink-0"
              :style="{ backgroundColor: `${STATUS_COLORS[entry.key] ?? '#94a3b8'}18` }"
            >
              <UIcon
                :name="STATUS_ICONS[entry.key] ?? 'i-lucide-circle'"
                class="w-4 h-4"
                :style="{ color: STATUS_COLORS[entry.key] ?? '#94a3b8' }"
              />
            </div>
            <span class="text-sm font-medium flex-1">{{ STATUS_LABELS[entry.key] ?? entry.key }}</span>
            <span class="text-sm font-bold tabular-nums">{{ entry.count }}</span>
            <span class="text-xs text-muted tabular-nums w-10 text-right">{{ entry.pct }}%</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
