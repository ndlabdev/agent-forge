<script setup lang="ts">
import { useAgentsQuery } from '~/queries/useAgents'
import { useAnalyticsOverviewQuery } from '~/queries/useAnalytics'
import { useCreditsQuery } from '~/queries/useCredits'
import { useRunsQuery } from '~/queries/useRuns'
import { useUserQuery } from '~/queries/useUser'

definePageMeta({ middleware: 'auth' })

const { data: userData } = useUserQuery()
const user = computed(() => userData.value?.data)
const { data: agentsData, isLoading: agentsLoading } = useAgentsQuery()
const { data: runsData, isLoading: runsLoading } = useRunsQuery()
const { data: credits } = useCreditsQuery()
const { data: analyticsData } = useAnalyticsOverviewQuery(30)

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
    iconBg: 'bg-amber-100 dark:bg-amber-900/30',
    iconColor: 'text-amber-600 dark:text-amber-400'
  },
  {
    label: 'Agents',
    value: agentsData.value?.pages[0]?.meta?.total ?? 0,
    icon: 'i-lucide-bot',
    iconBg: 'bg-blue-100 dark:bg-blue-900/30',
    iconColor: 'text-blue-600 dark:text-blue-400'
  },
  {
    label: 'Total Runs',
    value: analyticsOverview.value?.total_runs ?? 0,
    icon: 'i-lucide-play-circle',
    iconBg: 'bg-green-100 dark:bg-green-900/30',
    iconColor: 'text-green-600 dark:text-green-400'
  },
  {
    label: 'Tier',
    value: user.value?.tier ?? '\u2014',
    icon: 'i-lucide-award',
    iconBg: 'bg-violet-100 dark:bg-violet-900/30',
    iconColor: 'text-violet-600 dark:text-violet-400'
  }
])
</script>

<template>
  <UDashboardPanel id="home">
    <template #header>
      <UDashboardNavbar title="Dashboard">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
        <template #right>
          <BillingCreditBalance compact />
          <UColorModeButton
            size="sm"
            variant="ghost"
            color="neutral"
          />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-6 sm:space-y-8">
        <!-- Hero greeting -->
        <div class="relative overflow-hidden rounded-2xl bg-linear-to-br from-primary-500 to-primary-700 dark:from-primary-800 dark:to-primary-950 p-6 sm:p-8 text-white">
          <div class="absolute -top-10 -right-10 w-40 h-40 bg-white/10 rounded-full blur-2xl" />
          <div class="absolute bottom-0 left-1/3 w-32 h-32 bg-white/5 rounded-full blur-xl" />

          <div class="relative z-10">
            <p class="text-sm font-medium text-white/70">
              {{ greeting }}
            </p>
            <h1 class="text-2xl font-bold mt-1">
              {{ user?.name || 'Welcome back' }}
            </h1>
            <p class="text-sm text-white/60 mt-2 max-w-lg">
              Here's what's happening with your AI agents today.
            </p>
          </div>
        </div>

        <DashboardStatsGrid :stats="stats" />

        <!-- Two-column layout -->
        <div class="grid grid-cols-1 lg:grid-cols-3 gap-4 sm:gap-6">
          <div class="lg:col-span-2">
            <DashboardRecentRuns
              :runs="recentRuns"
              :is-loading="runsLoading"
            />
          </div>

          <div>
            <DashboardQuickActions />
            <DashboardAgentsList
              :agents="agents"
              :is-loading="agentsLoading"
            />
          </div>
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>
