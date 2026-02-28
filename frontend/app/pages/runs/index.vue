<script setup lang="ts">
import type { RunFilters } from '~/types/run'
import { useRunsQuery } from '~/queries/useRuns'

definePageMeta({ middleware: 'auth', keepalive: true })

// Single reactive filters object
const filters = ref<RunFilters>({})

const { data: runsData, isLoading, hasNextPage, isFetchingNextPage, fetchNextPage } = useRunsQuery(filters)
const showRunModal = ref(false)
const runs = computed(() => runsData.value?.pages.flatMap(p => p.data) ?? [])

// Status counts from backend
const counts = computed(() => {
  const c = runsData.value?.pages[0]?.meta?.counts ?? {}
  const total = Object.values(c).reduce((sum, v) => sum + v, 0)
  return { total, success: 0, error: 0, running: 0, pending: 0, timeout: 0, ...c }
})

const statusOptions = computed(() => [
  { label: 'All', value: undefined, count: counts.value.total },
  { label: 'Success', value: 'success', count: counts.value.success },
  { label: 'Error', value: 'error', count: counts.value.error },
  { label: 'Running', value: 'running', count: counts.value.running },
  { label: 'Timeout', value: 'timeout', count: counts.value.timeout }
])

function clearFilters() {
  filters.value = {}
}
</script>

<template>
  <UDashboardPanel id="runs">
    <template #header>
      <UDashboardNavbar title="Run History">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <UButton
            icon="i-lucide-play"
            @click="showRunModal = true"
          >
            New Run
          </UButton>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-5">
        <!-- Loading -->
        <div
          v-if="isLoading"
          class="space-y-3"
        >
          <div class="flex gap-2">
            <USkeleton
              v-for="i in 4"
              :key="i"
              class="h-8 w-20 rounded-full"
            />
          </div>
          <USkeleton
            v-for="i in 5"
            :key="i"
            class="h-16 rounded-xl"
          />
        </div>

        <!-- Empty (no runs at all, no filters active) -->
        <CommonEmptyState
          v-else-if="counts.total === 0 && !filters.agent && !filters.model && !filters.datePreset"
          icon="i-lucide-play-circle"
          title="No runs yet"
          description="Run an agent to see results here."
        >
          <UButton
            to="/agents"
            icon="i-lucide-bot"
            color="neutral"
            variant="outline"
          >
            Go to Agents
          </UButton>
        </CommonEmptyState>

        <!-- Content -->
        <template v-else>
          <RunFilterBar
            v-model="filters"
            :status-options="statusOptions"
          />

          <!-- Runs list -->
          <div
            v-if="runs.length > 0"
            class="space-y-2"
          >
            <RunCard
              v-for="run in runs"
              :key="run.id"
              :run="run"
            />
          </div>

          <!-- No results for filter -->
          <RunEmptyFilter
            v-if="runs.length === 0 && !isLoading"
            @clear="clearFilters"
          />

          <!-- Load more -->
          <div
            v-if="hasNextPage"
            class="flex justify-center pt-2"
          >
            <UButton
              variant="outline"
              color="neutral"
              :loading="isFetchingNextPage"
              icon="i-lucide-chevrons-down"
              @click="fetchNextPage()"
            >
              Load more
            </UButton>
          </div>
        </template>
      </div>

      <RunCreateModal v-model:open="showRunModal" />
    </template>
  </UDashboardPanel>
</template>
