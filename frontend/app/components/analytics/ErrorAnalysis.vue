<script setup lang="ts">
import type { AnalyticsFilter } from '~/types/analytics'
import { useErrorTrendQuery } from '~/queries/useAnalytics'

const props = defineProps<{
  filter: AnalyticsFilter
  enabled: boolean
}>()

const periodDays = computed(() =>
  props.filter.type === 'preset' ? props.filter.period : 30
)

const { data, isLoading } = useErrorTrendQuery(
  computed(() => props.filter),
  computed(() => props.enabled)
)
const errorTrend = computed(() => data.value?.data)
</script>

<template>
  <div>
    <h2 class="text-base font-semibold mb-4">
      Error Analysis
    </h2>
    <div class="grid grid-cols-1 lg:grid-cols-2 gap-4 sm:gap-6">
      <AnalyticsErrorTrend
        :daily="errorTrend?.daily ?? []"
        :period="periodDays"
        :loading="isLoading"
      />
      <AnalyticsErrorCategories
        :categories="errorTrend?.categories ?? []"
        :loading="isLoading"
      />
    </div>
  </div>
</template>
