<script setup lang="ts">
import { useAgentsQuery } from '~/queries/useAgents'
import { useDashboardSummaryQuery } from '~/queries/useDashboard'
import { useUserQuery } from '~/queries/useUser'
import { getErrorMessage } from '~/utils/error'

definePageMeta({ middleware: 'auth' })

// docs/DASHBOARD_PLAN.md: what needs you → what runs now and next → how the
// period went → back to what you were doing. Numbers, runs, agents and credits
// are the selected space's (yours, or an organization's); what needs you is
// from everywhere.
const { data: userData } = useUserQuery()
const user = computed(() => userData.value?.data)

const period = ref<7 | 30>(7)
const { data, isLoading, isError, error, refetch } = useDashboardSummaryQuery(period)
const d = computed(() => data.value?.data)

// Same list and order as /agents (recently used first), in the same space.
const space = computed(() => d.value ? (d.value.space.org_id ?? 'personal') : undefined)
const { data: agentsData, isLoading: agentsLoading } = useAgentsQuery(computed(() => ({ sort: 'recent' as const, space: space.value })))
const agents = computed(() => agentsData.value?.pages.flatMap(p => p.data) ?? [])

// Nothing run yet (a new account): no figures of zeros — Get started leads.
const hasActivity = computed(() => !!d.value && (d.value.getting_started.run || d.value.numbers.runs > 0))

const greeting = computed(() => {
  const hour = new Date().getHours()
  if (hour < 12) return 'Good morning'
  if (hour < 18) return 'Good afternoon'
  return 'Good evening'
})
</script>

<template>
  <UDashboardPanel id="home">
    <template #header>
      <UDashboardNavbar>
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>

        <template #title>
          <div class="min-w-0">
            <h1 class="text-lg font-semibold leading-tight">
              Dashboard
            </h1>
            <p class="text-xs text-toned truncate">
              {{ greeting }}, {{ user?.name || 'welcome back' }}<template v-if="d">
                · {{ d.space.org_id ? d.space.name : 'Personal' }}
              </template>
            </p>
          </div>
        </template>

        <template #right>
          <DashboardSpaceSwitch
            v-if="d"
            :org-id="d.space.org_id"
            class="hidden md:flex"
          />
          <UButton
            to="/agents/new"
            size="sm"
            icon="i-lucide-plus"
            class="primary-aa hidden sm:inline-flex"
            label="New agent"
          />
          <NotificationBell />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="primary-aa max-w-7xl w-full mx-auto space-y-5">
        <div
          v-if="isLoading"
          class="space-y-5"
          aria-busy="true"
        >
          <USkeleton class="h-28 rounded-xl" />
          <USkeleton class="h-36 rounded-xl" />
          <div class="grid grid-cols-1 lg:grid-cols-3 gap-5">
            <USkeleton class="h-72 rounded-xl lg:col-span-2" />
            <USkeleton class="h-72 rounded-xl" />
          </div>
        </div>

        <UAlert
          v-else-if="isError || !d"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-x"
          title="Couldn't load your dashboard"
          :description="getErrorMessage(error, '')"
          :actions="[{ label: 'Try again', color: 'neutral', variant: 'outline', onClick: () => { refetch() } }]"
        />

        <template v-else>
          <DashboardSpaceSwitch
            :org-id="d.space.org_id"
            class="md:hidden w-full max-w-none"
          />

          <DashboardGettingStarted
            v-if="user"
            :steps="d.getting_started"
            :user-id="user.id"
          />

          <DashboardAttention :items="d.attention" />
          <p
            v-if="!d.attention.length && hasActivity"
            class="flex items-center gap-2 text-sm text-toned"
            data-testid="dashboard-all-clear"
          >
            <UIcon
              name="i-lucide-circle-check"
              class="size-4 text-success"
            />
            Nothing needs you right now.
          </p>

          <DashboardKpis
            v-if="hasActivity"
            v-model:period="period"
            :numbers="d.numbers"
            :credits="d.credits"
            :space="d.space"
          />

          <div class="grid grid-cols-1 lg:grid-cols-3 gap-5 items-start">
            <DashboardRecentRuns
              v-if="d.recent_runs.length"
              :runs="d.recent_runs"
              class="lg:col-span-2"
            />
            <div
              class="space-y-5"
              :class="d.recent_runs.length ? '' : 'lg:col-span-3 grid grid-cols-1 md:grid-cols-2 gap-5 space-y-0'"
            >
              <DashboardNowNext
                v-if="hasActivity || d.upcoming.length"
                :running="d.running"
                :upcoming="d.upcoming"
              />
              <DashboardAgentsList
                :agents="agents"
                :is-loading="agentsLoading"
              />
            </div>
          </div>

          <DashboardRecentActivity v-if="d.space.org_id" />
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>
