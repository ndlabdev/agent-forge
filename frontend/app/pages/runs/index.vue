<script setup lang="ts">
import { useRunsQuery } from '~/queries/useRuns'

definePageMeta({ middleware: 'auth' })

const route = useRoute()
const agentFilter = computed(() => (route.query.agent_id as string) || undefined)
const statusFilter = ref<string | undefined>(undefined)

const { data: runsData, isLoading, hasNextPage, isFetchingNextPage, fetchNextPage } = useRunsQuery({
  agentId: agentFilter,
  status: statusFilter,
})
const runs = computed(() => runsData.value?.pages.flatMap(p => p.data) ?? [])

const counts = computed(() => {
  const c = runsData.value?.pages[0]?.meta?.counts ?? {}
  const total = Object.values(c).reduce((sum, v) => sum + v, 0)
  return { total, success: 0, error: 0, running: 0, pending: 0, timeout: 0, ...c }
})

const filterOptions = computed(() => [
  { label: 'All', value: undefined, count: counts.value.total },
  { label: 'Success', value: 'success', count: counts.value.success },
  { label: 'Error', value: 'error', count: counts.value.error },
  { label: 'Running', value: 'running', count: counts.value.running },
  { label: 'Timeout', value: 'timeout', count: counts.value.timeout },
])
</script>

<template>
  <UDashboardPanel id="runs">
    <template #header>
      <UDashboardNavbar title="Run History">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-6">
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

        <!-- Empty (no runs at all) -->
        <CommonEmptyState
          v-else-if="counts.total === 0"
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
          <!-- Status filter tabs -->
          <div class="flex items-center gap-2 flex-wrap">
            <button
              v-for="opt in filterOptions"
              :key="opt.label"
              class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium transition-all"
              :class="statusFilter === opt.value
                ? 'bg-primary-50 dark:bg-primary-950 text-primary-600 dark:text-primary-400 ring-1 ring-primary-200 dark:ring-primary-800'
                : 'bg-gray-100 dark:bg-gray-800 text-muted hover:bg-gray-200 dark:hover:bg-gray-700'"
              @click="statusFilter = opt.value"
            >
              {{ opt.label }}
              <span
                v-if="opt.count > 0"
                class="px-1.5 py-0.5 rounded-full text-[10px] leading-none"
                :class="statusFilter === opt.value
                  ? 'bg-primary-100 dark:bg-primary-900 text-primary-700 dark:text-primary-300'
                  : 'bg-gray-200 dark:bg-gray-700'"
              >
                {{ opt.count }}
              </span>
            </button>
          </div>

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
          <p
            v-if="runs.length === 0 && !isLoading"
            class="text-sm text-muted text-center py-8"
          >
            No runs with this status.
          </p>

          <!-- Load more -->
          <UButton
            v-if="hasNextPage"
            variant="outline"
            color="neutral"
            :loading="isFetchingNextPage"
            block
            @click="fetchNextPage()"
          >
            Load more
          </UButton>
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
