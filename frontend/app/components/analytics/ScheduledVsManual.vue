<script setup lang="ts">
import type { AnalyticsFilter, TriggerTypeStats } from '~/types/analytics'
import { useScheduledVsManualQuery } from '~/queries/useAnalytics'

const props = defineProps<{
  filter: AnalyticsFilter
  enabled: boolean
}>()

const { data, isLoading } = useScheduledVsManualQuery(
  computed(() => props.filter),
  computed(() => props.enabled)
)
const schedVsManual = computed(() => data.value?.data)
const hasData = computed(() =>
  !!schedVsManual.value
  && (schedVsManual.value.scheduled.run_count > 0 || schedVsManual.value.manual.run_count > 0)
)

function statItems(stats: TriggerTypeStats) {
  return [
    { label: 'Runs', value: String(stats.run_count), icon: 'i-lucide-play-circle' },
    { label: 'Success Rate', value: formatPercentage(stats.success_rate), icon: 'i-lucide-check-circle' },
    { label: 'Avg Duration', value: formatDuration(stats.avg_duration_ms), icon: 'i-lucide-timer' },
    { label: 'Total Cost', value: formatCost(stats.total_cost), icon: 'i-lucide-dollar-sign' }
  ]
}
</script>

<template>
  <div v-if="isLoading || hasData">
    <h2 class="text-base font-semibold mb-4">
      Scheduled vs Manual
    </h2>
    <div class="rounded-xl border border-default bg-default">
      <div class="px-5 pt-5">
        <h3 class="text-sm font-semibold">
          Scheduled vs Manual
        </h3>
        <p class="text-xs text-muted mt-0.5">
          Compare automated and manual runs
        </p>
      </div>

      <div class="px-5 pb-5 pt-4">
        <div
          v-if="isLoading"
          class="grid grid-cols-1 sm:grid-cols-2 gap-4"
        >
          <USkeleton class="h-40 rounded-xl" />
          <USkeleton class="h-40 rounded-xl" />
        </div>

        <div
          v-else-if="schedVsManual"
          class="grid grid-cols-1 sm:grid-cols-2 gap-4"
        >
          <!-- Scheduled -->
          <div class="rounded-xl border border-default bg-muted/30 p-4">
            <div class="flex items-center gap-2 mb-3">
              <UIcon
                name="i-lucide-calendar-clock"
                class="w-4 h-4 text-violet-500"
              />
              <span class="text-sm font-semibold">Scheduled</span>
            </div>
            <div class="space-y-2">
              <div
                v-for="item in statItems(schedVsManual.scheduled)"
                :key="item.label"
                class="flex items-center justify-between"
              >
                <span class="text-xs text-muted flex items-center gap-1.5">
                  <UIcon
                    :name="item.icon"
                    class="w-3 h-3"
                  />
                  {{ item.label }}
                </span>
                <span class="text-sm font-medium tabular-nums">{{ item.value }}</span>
              </div>
            </div>
          </div>

          <!-- Manual -->
          <div class="rounded-xl border border-default bg-muted/30 p-4">
            <div class="flex items-center gap-2 mb-3">
              <UIcon
                name="i-lucide-hand"
                class="w-4 h-4 text-blue-500"
              />
              <span class="text-sm font-semibold">Manual</span>
            </div>
            <div class="space-y-2">
              <div
                v-for="item in statItems(schedVsManual.manual)"
                :key="item.label"
                class="flex items-center justify-between"
              >
                <span class="text-xs text-muted flex items-center gap-1.5">
                  <UIcon
                    :name="item.icon"
                    class="w-3 h-3"
                  />
                  {{ item.label }}
                </span>
                <span class="text-sm font-medium tabular-nums">{{ item.value }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
