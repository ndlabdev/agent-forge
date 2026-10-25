<script setup lang="ts">
import type { RunFilters } from '~/types/run'
import { useRunsQuery } from '~/queries/useRuns'
import { useAgentQuery } from '~/queries/useAgents'

definePageMeta({ middleware: 'auth', keepalive: true })

// Single reactive filters object. A schedule's card links here with ?schedule=…
const route = useRoute()
const filters = ref<RunFilters>({ schedule: (route.query.schedule as string | undefined) || undefined })
watch(() => route.query.schedule, (schedule) => {
  filters.value = { ...filters.value, schedule: (schedule as string | undefined) || undefined }
})
function showAllRuns() {
  navigateTo({ path: '/runs', query: {} })
}

// An agent you manage: you may see everyone's runs on it (backend core/run_access).
const selectedAgent = computed(() => filters.value.agent ?? '')
const { data: selectedAgentData } = useAgentQuery(selectedAgent, computed(() => !!selectedAgent.value))
const managesSelected = computed(() => selectedAgentData.value?.data?.access === 'manage')
watch(managesSelected, (manages) => {
  if (!manages && filters.value.everyone) filters.value = { ...filters.value, everyone: undefined }
})
const everyone = computed({
  get: () => !!filters.value.everyone,
  set: (on: boolean) => { filters.value = { ...filters.value, everyone: on || undefined } }
})

const { data: runsData, isLoading, hasNextPage, isFetchingNextPage, fetchNextPage } = useRunsQuery(filters)
const showRunModal = ref(false)
const runs = computed(() => runsData.value?.pages.flatMap(p => p.data) ?? [])

// Status counts from backend
const counts = computed(() => {
  const c = runsData.value?.pages[0]?.meta?.counts ?? {}
  const total = Object.values(c).reduce((sum, v) => sum + v, 0)
  return { total, success: 0, error: 0, running: 0, pending: 0, timeout: 0, waiting_approval: 0, ...c }
})

const statusOptions = computed(() => [
  { label: 'All', value: undefined, count: counts.value.total },
  { label: 'Success', value: 'success', count: counts.value.success },
  { label: 'Error', value: 'error', count: counts.value.error },
  { label: 'Running', value: 'running', count: counts.value.running },
  { label: 'Awaiting approval', value: 'waiting_approval', count: counts.value.waiting_approval },
  { label: 'Timeout', value: 'timeout', count: counts.value.timeout }
])

function clearFilters() {
  filters.value = {}
}

// Run comparison selection
const MAX_COMPARE = 5
const selectedIds = ref<Set<string>>(new Set())
const compareMode = ref(false)

function toggleSelect(id: string) {
  const s = new Set(selectedIds.value)
  if (s.has(id)) s.delete(id)
  else if (s.size < MAX_COMPARE) s.add(id)
  selectedIds.value = s
}

function exitCompareMode() {
  compareMode.value = false
  selectedIds.value = new Set()
}

const compareUrl = computed(() =>
  `/runs/compare?ids=${[...selectedIds.value].join(',')}`
)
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
            v-if="!compareMode"
            icon="i-lucide-git-compare-arrows"
            color="neutral"
            variant="outline"
            size="sm"
            @click="compareMode = true"
          >
            Compare
          </UButton>
          <template v-else>
            <UButton
              color="neutral"
              variant="ghost"
              size="sm"
              @click="exitCompareMode"
            >
              Cancel
            </UButton>
            <UButton
              :to="compareUrl"
              icon="i-lucide-git-compare-arrows"
              size="sm"
              class="primary-aa"
              :disabled="selectedIds.size < 2"
            >
              Compare {{ selectedIds.size }} runs
            </UButton>
          </template>
          <UButton
            icon="i-lucide-play"
            size="sm"
            class="primary-aa"
            @click="showRunModal = true"
          >
            New Run
          </UButton>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="primary-aa space-y-5">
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
        <UEmpty
          v-else-if="counts.total === 0 && !filters.agent && !filters.model && !filters.datePreset"
          icon="i-lucide-play-circle"
          title="No runs yet"
          description="Run an agent to see results here."
          :actions="[{ label: 'Go to Agents', to: '/agents', icon: 'i-lucide-bot', color: 'neutral' as const, variant: 'outline' as const }]"
        />

        <!-- Content -->
        <template v-else>
          <div
            v-if="filters.schedule"
            class="flex items-center gap-2 text-sm text-muted"
            data-testid="runs-schedule-filter"
          >
            <UIcon
              name="i-lucide-calendar-clock"
              class="size-4"
            />
            Runs of one schedule
            <UButton
              size="xs"
              variant="link"
              @click="showAllRuns"
            >
              Show all runs
            </UButton>
          </div>
          <RunFilterBar
            v-model="filters"
            :status-options="statusOptions"
          />
          <div
            v-if="managesSelected"
            class="flex items-center gap-2 text-sm"
            data-testid="runs-everyone"
          >
            <USwitch v-model="everyone" />
            <span>Everyone's runs on this agent</span>
            <span class="text-xs text-muted">— you manage it</span>
          </div>

          <!-- Compare mode hint -->
          <div
            v-if="compareMode && runs.length > 0"
            class="flex items-center gap-2 rounded-lg border border-default bg-elevated/50 px-4 py-2.5 text-sm"
            role="status"
          >
            <UIcon
              name="i-lucide-info"
              class="size-4 shrink-0 text-toned"
            />
            Pick 2 to {{ MAX_COMPARE }} runs to compare — {{ selectedIds.size }} selected.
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
              :selectable="compareMode"
              :selected="selectedIds.has(run.id)"
              :full="selectedIds.size >= MAX_COMPARE"
              @toggle-select="toggleSelect(run.id)"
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
