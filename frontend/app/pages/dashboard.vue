<script setup lang="ts">
import { useAgentsQuery } from '~/queries/useAgents'
import { useAnalyticsOverviewQuery } from '~/queries/useAnalytics'
import { useCreditsQuery } from '~/queries/useCredits'
import { useRunsQuery } from '~/queries/useRuns'
import { useUserQuery } from '~/queries/useUser'

definePageMeta({ middleware: 'auth' })

const { data: userData } = useUserQuery()
const user = computed(() => userData.value?.data)
// Same list and order as /agents (recently used first), so the two share a cache.
const { data: agentsData, isLoading: agentsLoading } = useAgentsQuery({ sort: 'recent' })
const { data: runsData, isLoading: runsLoading, isError: runsError } = useRunsQuery()
const { data: credits } = useCreditsQuery()
const { data: analyticsData, isLoading: analyticsLoading, isError: analyticsError } = useAnalyticsOverviewQuery({ type: 'preset', period: 30 })

const agents = computed(() => agentsData.value?.pages.flatMap(p => p.data) ?? [])
const runs = computed(() => runsData.value?.pages.flatMap(p => p.data) ?? [])
const recentRuns = computed(() => runs.value.slice(0, 5))
const analyticsOverview = computed(() => analyticsData.value?.data)

const greeting = computed(() => {
  const hour = new Date().getHours()
  if (hour < 12) return 'Good morning'
  if (hour < 18) return 'Good afternoon'
  return 'Good evening'
})

const stats = computed(() => [
  {
    label: 'Credits',
    value: credits.value ?? 0,
    icon: 'i-lucide-coins',
    color: 'amber' as const
  },
  {
    label: 'Agents',
    value: agentsData.value?.pages[0]?.meta?.total ?? 0,
    icon: 'i-lucide-bot',
    color: 'blue' as const
  },
  {
    label: 'Total Runs',
    value: analyticsOverview.value?.total_runs ?? 0,
    icon: 'i-lucide-play-circle',
    color: 'green' as const
  },
  {
    label: 'Tier',
    value: user.value?.tier ?? '\u2014',
    icon: 'i-lucide-award',
    color: 'violet' as const
  }
])
</script>

<template>
  <UDashboardPanel id="home">
    <template #header>
      <UDashboardNavbar>
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>

        <template #title>
          <div>
            <p class="text-xs text-muted font-medium">
              {{ greeting }},
            </p>
            <h1 class="text-lg font-semibold leading-tight">
              {{ user?.name || 'Welcome back' }}
            </h1>
          </div>
        </template>

        <template #right>
          <BillingCreditBalance compact />
          <NotificationBell />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="primary-aa space-y-6">
        <DashboardStatsGrid :stats="stats" />

        <DashboardQuickActions />

        <div class="grid grid-cols-1 lg:grid-cols-5 gap-6">
          <div class="lg:col-span-3">
            <DashboardActivityChart
              :daily-runs="analyticsOverview?.daily_runs ?? []"
              :loading="analyticsLoading"
              :error="analyticsError"
            />
          </div>

          <div class="lg:col-span-2">
            <DashboardStatusOverview
              :status-counts="analyticsOverview?.status_counts"
              :total-runs="analyticsOverview?.total_runs ?? 0"
              :loading="analyticsLoading"
              :error="analyticsError"
            />
          </div>
        </div>

        <div class="grid grid-cols-1 lg:grid-cols-5 gap-6">
          <div class="lg:col-span-3">
            <DashboardRecentRuns
              :runs="recentRuns"
              :is-loading="runsLoading"
              :error="runsError"
            />
          </div>

          <div class="lg:col-span-2">
            <DashboardAgentsList
              :agents="agents"
              :is-loading="agentsLoading"
            />
          </div>
        </div>

        <!-- Recent Activity (org users only) -->
        <div
          v-if="user?.active_org_id"
          class="grid grid-cols-1 lg:grid-cols-5 gap-6"
        >
          <div class="lg:col-span-3">
            <DashboardRecentActivity />
          </div>
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
