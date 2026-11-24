<script setup lang="ts">
import type { RunFilters } from '~/types/run'
import type { RunReason } from '~/types/analytics'
import { RUN_REASON, filtersFromQuery, filtersToQuery, groupedView } from '~/utils/runs'
import { useRunsQuery } from '~/queries/useRuns'
import { useAgentQuery } from '~/queries/useAgents'

definePageMeta({ middleware: 'auth', keepalive: true })

// The filters live in the URL (docs/RUNS_UI_PLAN.md R2): back, reload and a
// shared link keep them. A schedule's card links here with ?schedule=…
const route = useRoute()
const router = useRouter()
const filters = ref<RunFilters>(filtersFromQuery(route.query))
watch(filters, (f) => {
  const query = filtersToQuery(f)
  if (JSON.stringify(query) !== JSON.stringify(filtersToQuery(filtersFromQuery(route.query)))) {
    router.replace({ query })
  }
}, { deep: true })
watch(() => route.query, (q) => {
  const next = filtersFromQuery(q)
  if (JSON.stringify(filtersToQuery(next)) !== JSON.stringify(filtersToQuery(filters.value))) filters.value = next
})
function showAllRuns() {
  filters.value = { ...filters.value, schedule: undefined }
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

// One line per piece of work, unless a filter asks for runs one by one (utils/runs.groupedView).
const grouped = computed(() => groupedView(filters.value))
const view = computed({
  get: () => grouped.value ? 'grouped' : 'all',
  set: (v: string) => {
    filters.value = v === 'all'
      ? { ...filters.value, view: 'all' }
      : { q: filters.value.q, agent: filters.value.agent }
  }
})
const VIEWS = [
  { label: 'By piece of work', value: 'grouped', icon: 'i-lucide-rows-3' },
  { label: 'Every run', value: 'all', icon: 'i-lucide-list' }
]
const groupsEmpty = ref(false)

const { data: runsData, isLoading, isError, error, refetch, hasNextPage, isFetchingNextPage, fetchNextPage } = useRunsQuery(filters, computed(() => !grouped.value))
const showRunModal = ref(false)
const runs = computed(() => runsData.value?.pages.flatMap(p => p.data) ?? [])

// Status counts from backend
const counts = computed(() => {
  const c = runsData.value?.pages[0]?.meta?.counts ?? {}
  const total = Object.values(c).reduce((sum, v) => sum + v, 0)
  return { total, success: 0, error: 0, running: 0, pending: 0, timeout: 0, waiting_approval: 0, cancelled: 0, ...c }
})

const statusOptions = computed(() => [
  { label: 'All', value: undefined, count: counts.value.total },
  { label: 'Success', value: 'success', count: counts.value.success },
  { label: 'Failed', value: 'error', count: counts.value.error },
  { label: 'Running', value: 'running', count: counts.value.running },
  { label: 'Awaiting approval', value: 'waiting_approval', count: counts.value.waiting_approval },
  { label: 'Timed out', value: 'timeout', count: counts.value.timeout },
  // Runs someone stopped: a tab once there are some
  ...(counts.value.cancelled || filters.value.status === 'cancelled'
    ? [{ label: 'Stopped', value: 'cancelled', count: counts.value.cancelled }]
    : [])
])

function clearFilters() {
  filters.value = {}
}
const filtered = computed(() => {
  const f = filters.value
  return !!(f.q || f.source || f.agent || f.model || f.datePreset || f.status || f.schedule || f.from || f.reason
    || f.batch || f.session)
})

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

function startCompare() {
  if (grouped.value) filters.value = { ...filters.value, view: 'all' }
  compareMode.value = true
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
      <AppNavbar title="Runs">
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
            @click="startCompare"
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
      </AppNavbar>
    </template>

    <template #body>
      <div class="primary-aa space-y-5">
        <!-- Loading -->
        <div
          v-if="isLoading && !grouped"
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

        <UAlert
          v-else-if="isError && !grouped"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-x"
          title="Couldn't load your runs"
          :description="getErrorMessage(error, '')"
          :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }]"
        />

        <!-- Empty (no runs at all, no filters active) -->
        <UEmpty
          v-else-if="(grouped ? groupsEmpty : counts.total === 0) && !filtered"
          icon="i-lucide-play-circle"
          title="No runs yet"
          description="Every answer an agent gives — here, in a chat, on a schedule or on your website — shows up here, with its steps and what it cost."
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
          <!-- From Analytics or Activity: a range of days, failed runs, a reason (docs/ANALYTICS_PLAN.md AN2) -->
          <div
            v-if="filters.from || filters.reason || filters.status === 'failed'"
            class="flex flex-wrap items-center gap-2 text-sm"
            data-testid="runs-analytics-filters"
          >
            <UBadge
              v-if="filters.from && filters.to"
              color="neutral"
              variant="outline"
              size="md"
            >
              {{ filters.from === filters.to ? formatDay(filters.from) : `${formatDay(filters.from)} – ${formatDay(filters.to)}` }}
              <UButton
                size="xs"
                variant="link"
                color="neutral"
                icon="i-lucide-x"
                :aria-label="`Any day, not only ${filters.from} to ${filters.to}`"
                class="-me-1"
                @click="filters = { ...filters, from: undefined, to: undefined, days: undefined }"
              />
            </UBadge>
            <UBadge
              v-if="filters.status === 'failed'"
              color="neutral"
              variant="outline"
              size="md"
            >
              Failed (errors and time-outs)
              <UButton
                size="xs"
                variant="link"
                color="neutral"
                icon="i-lucide-x"
                aria-label="Any status"
                class="-me-1"
                @click="filters = { ...filters, status: undefined, reason: undefined }"
              />
            </UBadge>
            <UBadge
              v-if="filters.reason"
              color="neutral"
              variant="outline"
              size="md"
            >
              Why: {{ RUN_REASON[filters.reason as RunReason]?.label ?? filters.reason }}
              <UButton
                size="xs"
                variant="link"
                color="neutral"
                icon="i-lucide-x"
                aria-label="Any reason"
                class="-me-1"
                @click="filters = { ...filters, reason: undefined }"
              />
            </UBadge>
            <NuxtLink
              :to="filters.days === 'local' ? '/activity' : '/analytics'"
              class="text-xs text-toned underline underline-offset-2"
            >{{ filters.days === 'local' ? 'Back to Activity' : 'Back to Analytics' }}</NuxtLink>
          </div>
          <RunNeedsYou v-if="grouped" />
          <UTabs
            v-model="view"
            :items="VIEWS"
            :content="false"
            size="sm"
            aria-label="How the runs are listed"
            class="w-fit"
            data-testid="runs-view"
          />
          <RunFilterBar
            v-model="filters"
            :status-options="grouped ? statusOptions.map(o => ({ ...o, count: 0 })) : statusOptions"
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

          <RunGroupList
            v-if="grouped"
            :filters="{ agent: filters.agent, q: filters.q }"
            @empty="groupsEmpty = $event"
          />
          <!-- Runs list -->
          <div
            v-else-if="runs.length > 0"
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
            v-if="grouped ? groupsEmpty && filtered : runs.length === 0 && !isLoading"
            @clear="clearFilters"
          />

          <!-- Load more -->
          <div
            v-if="hasNextPage && !grouped"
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
