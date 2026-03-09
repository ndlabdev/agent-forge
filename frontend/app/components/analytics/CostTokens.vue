<script setup lang="ts">
import type { AnalyticsFilter } from '~/types/analytics'
import { useCostTrendQuery } from '~/queries/useAnalytics'

const props = defineProps<{
  filter: AnalyticsFilter
  enabled: boolean
}>()

const periodDays = computed(() =>
  props.filter.type === 'preset' ? props.filter.period : 30
)

const { data, isLoading } = useCostTrendQuery(
  computed(() => props.filter),
  computed(() => props.enabled)
)
const costTrend = computed(() => data.value?.data)
</script>

<template>
  <div>
    <h2 class="text-base font-semibold mb-4">
      Cost & Tokens
    </h2>
    <div class="grid grid-cols-1 lg:grid-cols-2 gap-4 sm:gap-6">
      <AnalyticsCostTrend
        :daily="costTrend?.daily ?? []"
        :total-cost="costTrend?.total_cost ?? 0"
        :period="periodDays"
        :loading="isLoading"
      />
      <AnalyticsTokenTrend
        :daily="costTrend?.daily ?? []"
        :total-tokens="costTrend?.total_tokens ?? 0"
        :period="periodDays"
        :loading="isLoading"
      />
    </div>
  </div>
</template>
