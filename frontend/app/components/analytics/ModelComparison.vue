<script setup lang="ts">
import type { AnalyticsFilter } from '~/types/analytics'
import { useModelComparisonQuery } from '~/queries/useAnalytics'

const { modelLabels } = useAIModelMaps()

const props = defineProps<{
  filter: AnalyticsFilter
  enabled: boolean
}>()

const { data, isLoading } = useModelComparisonQuery(
  computed(() => props.filter),
  computed(() => props.enabled)
)
const models = computed(() => data.value?.data?.models ?? [])
</script>

<template>
  <div>
    <h2 class="text-base font-semibold mb-4">
      Model Performance
    </h2>
    <div class="rounded-xl border border-default bg-default">
      <div class="px-5 pt-5">
        <h3 class="text-sm font-semibold">
          Model Performance
        </h3>
        <p class="text-xs text-muted mt-0.5">
          Compare metrics across models
        </p>
      </div>

      <div class="px-5 pb-5 pt-4">
        <div v-if="isLoading">
          <USkeleton
            v-for="i in 3"
            :key="i"
            class="h-12 rounded-lg mb-2"
          />
        </div>

        <div
          v-else-if="models.length === 0"
          class="py-8 flex flex-col items-center justify-center gap-3"
        >
          <div class="flex items-center justify-center w-12 h-12 rounded-xl bg-muted/50">
            <UIcon
              name="i-lucide-cpu"
              class="w-6 h-6 text-muted"
            />
          </div>
          <p class="text-sm text-muted">
            No model data available
          </p>
        </div>

        <div
          v-else
          class="overflow-x-auto"
        >
          <table class="w-full text-sm">
            <thead>
              <tr class="text-xs text-muted border-b border-default">
                <th class="text-left py-2 pr-3 font-medium">
                  Model
                </th>
                <th class="text-right py-2 px-3 font-medium">
                  Runs
                </th>
                <th class="text-right py-2 px-3 font-medium">
                  Success
                </th>
                <th class="text-right py-2 px-3 font-medium">
                  Avg Duration
                </th>
                <th class="text-right py-2 px-3 font-medium">
                  Avg Tokens
                </th>
                <th class="text-right py-2 pl-3 font-medium">
                  Total Cost
                </th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="m in models"
                :key="m.model"
                class="border-b border-default/50 last:border-0"
              >
                <td class="py-2.5 pr-3">
                  <span class="font-medium">{{ modelLabels[m.model] ?? m.model }}</span>
                </td>
                <td class="text-right py-2.5 px-3 tabular-nums">
                  {{ m.run_count }}
                </td>
                <td
                  class="text-right py-2.5 px-3 tabular-nums"
                  :class="getSuccessRateColor(Math.round(m.success_rate * 100))"
                >
                  {{ formatPercentage(m.success_rate) }}
                </td>
                <td class="text-right py-2.5 px-3 tabular-nums text-muted">
                  {{ formatDuration(m.avg_duration_ms) }}
                </td>
                <td class="text-right py-2.5 px-3 tabular-nums text-muted">
                  {{ formatNumber(Math.round(m.avg_tokens)) }}
                </td>
                <td class="text-right py-2.5 pl-3 tabular-nums font-medium">
                  {{ formatCost(m.total_cost) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>
