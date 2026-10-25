<script setup lang="ts">
import type { RunOut } from '~/types/run'
import type { ApiResponse } from '~/types/api'
import { useQueries } from '@tanstack/vue-query'
import { queryKeys } from '~/queries/keys'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const { api } = useApi()

const runIds = computed(() => {
  const ids = route.query.ids
  if (!ids) return []
  return (typeof ids === 'string' ? ids : ids[0] ?? '').split(',').filter(Boolean)
})

// Fetch all runs in parallel using individual queries
const queries = computed(() =>
  runIds.value.map(id => ({
    queryKey: queryKeys.runs.detail(id),
    queryFn: () => api<ApiResponse<RunOut>>(`/runs/${id}`),
    staleTime: 60_000
  }))
)

const results = useQueries({ queries })

const isLoading = computed(() => results.value.some(q => q.isLoading))
const runs = computed<RunOut[]>(() =>
  results.value
    .map(q => (q.data as ApiResponse<RunOut> | undefined)?.data)
    .filter((r): r is RunOut => r != null)
)

const gridClass = computed(() =>
  runs.value.length === 2 ? 'grid-cols-1 lg:grid-cols-2' : 'grid-cols-1 lg:grid-cols-2 xl:grid-cols-3'
)

const hasSteps = computed(() => runs.value.some(r => r.steps?.length))
</script>

<template>
  <UDashboardPanel id="run-compare">
    <template #header>
      <UDashboardNavbar>
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>

        <template #title>
          <div class="flex items-center gap-2.5">
            <UButton
              to="/runs"
              icon="i-lucide-arrow-left"
              color="neutral"
              variant="ghost"
              size="xs"
              aria-label="Runs"
            />
            <USeparator
              orientation="vertical"
              class="h-4"
            />
            <span class="text-sm font-semibold">Compare Runs</span>
            <UBadge
              color="neutral"
              variant="outline"
              size="md"
            >
              {{ runs.length }} runs
            </UBadge>
          </div>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <!-- No runs selected -->
      <UEmpty
        v-if="!runIds.length"
        icon="i-lucide-git-compare-arrows"
        title="No runs selected"
        description="Pick 2 or more runs on the Runs page to compare them."
        :actions="[{ label: 'Go to Runs', to: '/runs', icon: 'i-lucide-arrow-left', color: 'neutral' as const, variant: 'outline' as const }]"
      />

      <!-- Loading -->
      <div
        v-else-if="isLoading"
        class="space-y-4"
      >
        <USkeleton class="h-40 rounded-xl" />
        <USkeleton class="h-60 rounded-xl" />
      </div>

      <!-- Comparison content -->
      <div
        v-else-if="runs.length >= 2"
        class="primary-aa space-y-6"
      >
        <RunCompareMetrics :runs="runs" />
        <RunCompareOutputs
          :runs="runs"
          :grid-class="gridClass"
        />
        <RunCompareSteps
          v-if="hasSteps"
          :runs="runs"
          :grid-class="gridClass"
        />
      </div>

      <!-- Less than 2 runs loaded -->
      <UEmpty
        v-else-if="!isLoading"
        icon="i-lucide-git-compare-arrows"
        title="Could not load runs"
        description="Some of the selected runs may have been deleted. Select at least 2 runs to compare."
        :actions="[{ label: 'Back to Runs', to: '/runs', icon: 'i-lucide-arrow-left', color: 'neutral' as const, variant: 'outline' as const }]"
      />
    </template>
  </UDashboardPanel>
</template>
